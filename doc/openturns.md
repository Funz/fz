# OpenTURNS: an fz code as an `ot.Function` (prototype)

[OpenTURNS](https://openturns.github.io/) covers uncertainty quantification: probabilistic
modelling, design of experiments, Sobol' indices, reliability (FORM/SORM, subset sampling),
metamodels (kriging, polynomial chaos), calibration. Its algorithms evaluate an
`ot.Function`. The prototype in `examples/openturns/fz_openturns.py` builds that function
from an fz model: OpenTURNS chooses the points, fz runs the cases.

Status: **prototype**, shipped as an example, not part of the fz API (`import fz` does not
provide it). OpenTURNS is not a dependency of fz: `pip install openturns`.

## When to use it (and when not)

- Useful when the cases must run on `ssh://`, `slurm://` or `funz://` calculators, in
  parallel, with retries and `cache://`, or when the code already has an fz model
  (`fz install`).
- Not useful for a code that runs locally and quickly: OpenTURNS `coupling_tools`
  (template substitution, output parsing) or a plain `ot.PythonFunction` do the same with
  less overhead (one process and one directory per case here).

## Usage

```python
import sys
sys.path.insert(0, "examples/openturns")      # the prototype is not installed with fz
import openturns as ot
from fz_openturns import fz_function

model = {
    "varprefix": "$", "delim": "{}",
    "output": {"y": "grep '^y = ' output.txt | cut -d= -f2"},
}
f = fz_function(
    "input.txt", model,
    input_names=["x1", "x2", "x3"],           # order of the OpenTURNS input vector
    output_names=["y"],                       # scalar fz outputs
    calculators=["sh://bash ishigami.sh"] * 4,  # 4 cases in parallel
    results_dir="results_ot",
)

dist = ot.JointDistribution([ot.Uniform(-3.14159, 3.14159)] * 3)
X = ot.SobolIndicesExperiment(dist, 200).generate()
Y = f(X)                                       # one fzr call for the 1000 points
sobol = ot.MartinezSensitivityAlgorithm(X, Y, 200)
print(sobol.getFirstOrderIndices(), sobol.getTotalOrderIndices())
```

Complete script: `examples/openturns/sobol_demo.py` (Ishigami function as a bash/awk
"code"; `python examples/openturns/sobol_demo.py --size 200 --workers 4`).

## Behaviour

| Aspect | Behaviour |
|--------|-----------|
| Batching | A sample evaluated by OpenTURNS becomes **one** `fz.fzr` call with a DataFrame design (one row per point, no factorial product), so fz parallelises it over the calculators. A point evaluated alone is one `fzr` call. |
| Directories | Each call writes `results_dir/batch_NNNN/`. Numbering continues from the directories already on disk (also across Python sessions); an existing directory is never reused. |
| Repeated points | `fzr` refuses duplicate rows: each distinct point is run once and its result is copied to the repeated rows. |
| Case names | `case_naming="hash"` by default (names built from full-precision floats exceed filename limits once there are many inputs). Override with `case_naming=...`. |
| Failed case | A case fails when an output is missing or its status is not `done` (a code can write outputs and still exit non-zero). `on_failure="raise"` (default) raises `FzFunctionError` with the status and error of the first failed cases. `on_failure="nan"` returns NaN; most OpenTURNS algorithms reject NaN, so filter the sample first. |
| Reuse | `reuse=True` adds `cache://results_dir/batch_*` before the calculators (also before the default ones when `calculators=None`): a point already computed in an earlier batch is not rerun. `ot.MemoizeFunction(f)` does the same in memory only. |
| Copies | OpenTURNS deep-copies the Python callable when it clones a function (many algorithms do). Copies share the batch counter and numbering. |
| Extra arguments | Other keyword arguments go to `fzr` (`timeout`, `input_static`, `callbacks`, `case_naming`). |

## Limits of the prototype

- Outputs must be scalar: a vector output is refused (declare one fz output per component).
- Variables of the input files that are not in `input_names` need a default value
  (`${var~default}`), otherwise `fzr` fails.
- No gradient: OpenTURNS falls back to finite differences, i.e. `2 * d` (centred) cases per
  gradient, each one an fz run (FORM, BFGS). Each finite-difference sample is one batch.
- Algorithms that evaluate one point at a time (sequential FORM iterations, some optimizers)
  gain nothing from fz parallelism; sample-based ones (Monte Carlo, Sobol', LHS, chaos,
  kriging fit) do.
- The reverse coupling (OpenTURNS algorithms as `fzd` plugins) is not covered: see
  [custom-algorithms.md](custom-algorithms.md) for the `fzd` interface, which takes
  bounds, not distributions, and a scalar output.
