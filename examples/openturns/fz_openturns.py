"""Expose an fz-wrapped simulation code as an OpenTURNS ``ot.Function`` (prototype).

OpenTURNS drives the study (design of experiments, sensitivity analysis, reliability,
metamodels, calibration); fz runs the cases (parallelism, ssh/slurm/funz calculators,
retries, cache). Each sample OpenTURNS evaluates becomes one ``fz.fzr`` call with a
DataFrame design (one row per point, no factorial product).

Usage::

    import openturns as ot
    from fz_openturns import fz_function

    f = fz_function("input.txt", model, ["x1", "x2"], ["y"],
                    calculators=["sh://bash calc.sh"] * 4)
    X = ot.LHSExperiment(ot.JointDistribution([ot.Uniform(0, 1)] * 2), 20).generate()
    Y = f(X)            # 20 cases, run by fz, in one batch

Prototype: lives in examples/, is not part of the fz public API.
"""
import math
from pathlib import Path

import openturns as ot
import pandas as pd

import fz

__all__ = ["fz_function", "FzFunctionError"]


class FzFunctionError(RuntimeError):
    """Raised when cases fail and ``on_failure="raise"``."""


def _to_float(value):
    """Convert one fzr output cell to float; NaN for a missing value."""
    if value is None:
        return math.nan
    if isinstance(value, (list, tuple, dict)):
        raise TypeError(
            f"non-scalar output {value!r}: declare one scalar output per OpenTURNS "
            "output (e.g. one fz output expression per vector component)"
        )
    try:
        if pd.isna(value):
            return math.nan
    except (TypeError, ValueError):
        pass
    return float(value)


class _FzBatch:
    """Callable mapping an (n, d) sample to an (n, p) list, through one fzr call."""

    def __init__(self, input_path, model, input_names, output_names, calculators,
                 results_dir, on_failure, reuse, fzr_kwargs):
        self.input_path = str(input_path)
        self.model = model
        self.input_names = list(input_names)
        self.output_names = list(output_names)
        self.calculators = calculators
        self.results_dir = Path(results_dir)
        self.on_failure = on_failure
        self.reuse = reuse
        self.fzr_kwargs = dict(fzr_kwargs)
        # "path" names are built from full-precision floats of every input: they exceed
        # filename length limits from a few dozen inputs on. "hash" stays short and stable.
        self.fzr_kwargs.setdefault("case_naming", "hash")
        self.n_batches = 0
        self.n_cases = 0

    # OpenTURNS deep-copies the Python callable when it clones a Function (which many
    # algorithms do): without this, each copy restarts its batch counter. A copy shares
    # this object, so the counters and the batch numbering stay global to the function.
    def __deepcopy__(self, memo):
        return self

    def __copy__(self):
        return self

    def _next_batch_dir(self):
        # Never reuse a directory: fzr would rename the old one and add it as cache://
        # silently. Number from what exists on disk (also across Python sessions).
        n = self.n_batches + 1
        while (self.results_dir / f"batch_{n:04d}").exists():
            n += 1
        return self.results_dir / f"batch_{n:04d}"

    def _calculators(self):
        calcs = self.calculators
        if not self.reuse or not any(self.results_dir.glob("batch_*")):
            return calcs
        if calcs is None:
            # Resolve the default as fzr does (calculators of .fz/calculators/ supporting
            # the model, else local sh://), so the cache can be put in front of it.
            # Private fz helpers: acceptable in this prototype, to replace if it moves to fz/.
            from fz.core import _resolve_model
            from fz.helpers import _resolve_calculators_arg
            model = _resolve_model(self.model)
            model_id = model.get("id") if isinstance(model, dict) else None
            calcs = _resolve_calculators_arg(None, model_name=model_id)
        if isinstance(calcs, (str, dict)):
            calcs = [calcs]
        return [f"cache://{self.results_dir.as_posix()}/batch_*"] + list(calcs)

    def __call__(self, X):
        X = [tuple(map(float, x)) for x in X]
        if not X:
            return []
        # fzr refuses duplicate rows, and OpenTURNS designs may repeat points (bootstrap,
        # discrete marginals, MemoizeFunction off): run each distinct point once.
        unique = list(dict.fromkeys(X))
        row_of = {x: i for i, x in enumerate(unique)}
        design = pd.DataFrame(unique, columns=self.input_names)
        batch_dir = self._next_batch_dir()
        res = fz.fzr(self.input_path, design, self.model,
                     results_dir=str(batch_dir),
                     calculators=self._calculators(),
                     **self.fzr_kwargs)
        self.n_batches += 1
        self.n_cases += len(unique)

        if not isinstance(res, pd.DataFrame):
            res = pd.DataFrame(res)
        if len(res) != len(unique):
            raise FzFunctionError(f"fzr returned {len(res)} rows for {len(unique)} points")
        missing = [o for o in self.output_names if o not in res.columns]
        if missing:
            raise FzFunctionError(
                f"outputs {missing} absent from fzr results (columns: {list(res.columns)})"
            )

        # fzr keeps the design order; check it rather than assume it.
        for name in self.input_names:
            got = pd.to_numeric(res[name], errors="coerce").to_numpy(dtype=float)
            exp = design[name].to_numpy(dtype=float)
            if not all(math.isclose(g, e, rel_tol=1e-9, abs_tol=1e-12) for g, e in zip(got, exp)):
                raise FzFunctionError(f"fzr results are not in design order (column {name!r})")

        Yu = [[_to_float(v) for v in row] for row in res[self.output_names].itertuples(index=False)]

        # A case can write its outputs and still fail (non-zero exit, timeout): fzr parses
        # them and keeps the failed status. Any status other than "done" is a failure.
        statuses = list(res["status"]) if "status" in res.columns else [None] * len(Yu)
        failed = [i for i, y in enumerate(Yu)
                  if any(math.isnan(v) for v in y)
                  or (statuses[i] is not None and statuses[i] != "done")]
        for i in failed:
            Yu[i] = [math.nan] * len(self.output_names)
        if failed and self.on_failure == "raise":
            detail = []
            for i in failed[:5]:
                status = res["status"].iloc[i] if "status" in res.columns else "?"
                error = res["error"].iloc[i] if "error" in res.columns else ""
                detail.append(f"  {dict(zip(self.input_names, unique[i]))}: {status} {error}")
            raise FzFunctionError(
                f"{len(failed)}/{len(unique)} case(s) failed or without output in {batch_dir}:\n"
                + "\n".join(detail)
            )
        return [list(Yu[row_of[x]]) for x in X]


def fz_function(input_path, model, input_names, output_names, calculators=None,
                results_dir="results_ot", on_failure="raise", reuse=False, **fzr_kwargs):
    """Build an ``ot.Function`` whose evaluations are fz runs.

    Args:
        input_path: fz input file or directory (as for ``fz.fzr``).
        model: fz model dict or alias.
        input_names: fz variable names, in the order of the OpenTURNS input vector.
            Variables of the input files not listed here must have a default value.
        output_names: fz output names (scalar), in the order of the output vector.
        calculators: fz calculators. Give several (e.g. ``["sh://bash calc.sh"] * 4``)
            to run the cases of a sample in parallel.
        results_dir: parent directory; each sample evaluation writes ``batch_NNNN/``.
        on_failure: ``"raise"`` (default) raises ``FzFunctionError`` when a case has no
            output or a status other than ``"done"`` (even if it wrote outputs); ``"nan"``
            returns NaN for it (most OpenTURNS algorithms reject NaN:
            filter the sample before using it).
        reuse: if True, every batch also looks up the previous batches with
            ``cache://<results_dir>/batch_*`` before computing.
        **fzr_kwargs: passed to ``fz.fzr`` (``timeout``, ``case_naming``, ``input_static``,
            ``callbacks``). ``case_naming`` defaults to ``"hash"`` here.

    Returns:
        ``ot.Function`` (an ``ot.PythonFunction``) with the input/output description set.
        Its attribute ``fz_batch`` is the batch runner (counters ``n_batches`` and
        ``n_cases``, the number of distinct points actually run).
    """
    if on_failure not in ("raise", "nan"):
        raise ValueError(f"on_failure must be 'raise' or 'nan', got {on_failure!r}")
    input_names, output_names = list(input_names), list(output_names)
    if not input_names or not output_names:
        raise ValueError("input_names and output_names must be non-empty")

    batch = _FzBatch(input_path, model, input_names, output_names, calculators,
                     results_dir, on_failure, reuse, fzr_kwargs)

    def _exec(x):
        return batch([x])[0]

    f = ot.PythonFunction(len(input_names), len(output_names), func=_exec,
                          func_sample=batch)
    f.setInputDescription(input_names)
    f.setOutputDescription(output_names)
    f.fz_batch = batch
    return f
