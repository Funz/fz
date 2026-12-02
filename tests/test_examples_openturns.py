"""Tests of the OpenTURNS prototype bridge (examples/openturns/fz_openturns.py).

Skipped when openturns is not installed (it is not a dependency of fz).
"""
import copy
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ot = pytest.importorskip("openturns")

EXAMPLE_DIR = Path(__file__).resolve().parent.parent / "examples" / "openturns"


def _load_bridge():
    spec = importlib.util.spec_from_file_location("fz_openturns", EXAMPLE_DIR / "fz_openturns.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bridge = _load_bridge()

MODEL = {
    "varprefix": "$",
    "delim": "{}",
    "output": {
        "y": "grep '^y = ' output.txt | cut -d= -f2",
        "z": "grep '^z = ' output.txt | cut -d= -f2",
    },
}


@pytest.fixture
def linear_code():
    """y = x1 + 2*x2, z = x1*x2; fails (no output) when x1 > 0.9. Logs each run."""
    Path("input.txt").write_text("x1 = ${x1}\nx2 = ${x2}\n")
    log = (Path.cwd() / "runs.log").as_posix()
    Path("calc.sh").write_bytes((
        "#!/bin/bash\n"
        f"echo run >> '{log}'\n"
        "awk -F= '/^x1/{a=$2} /^x2/{b=$2} END{if (a > 0.9) exit 1; "
        "printf \"y = %.15g\\nz = %.15g\\n\", a+2*b, a*b}' input.txt > output.txt\n"
    ).encode())

    def n_runs():
        return len(Path(log).read_text().splitlines()) if Path(log).exists() else 0

    return n_runs


def _f(**kw):
    if "calculators" not in kw:
        kw["calculators"] = ["sh://bash calc.sh"] * 4
    return bridge.fz_function("input.txt", MODEL, ["x1", "x2"], ["y", "z"], **kw)


def _uniform_sample(n, seed=1):
    ot.RandomGenerator.SetSeed(seed)
    return ot.JointDistribution([ot.Uniform(0.0, 0.8)] * 2).getSample(n)


def test_point_and_sample_evaluation(linear_code):
    f = _f()
    assert list(f.getInputDescription()) == ["x1", "x2"]
    assert list(f.getOutputDescription()) == ["y", "z"]

    assert list(f([0.25, 0.5])) == pytest.approx([1.25, 0.125])

    X = _uniform_sample(10)
    Y = f(X)
    assert Y.getSize() == 10 and Y.getDimension() == 2
    for x, y in zip(X, Y):
        assert y[0] == pytest.approx(x[0] + 2 * x[1], abs=1e-12)
        assert y[1] == pytest.approx(x[0] * x[1], abs=1e-12)
    assert f.fz_batch.n_batches == 2
    assert sorted(p.name for p in Path("results_ot").iterdir()) == ["batch_0001", "batch_0002"]


def test_duplicate_points_run_once(linear_code):
    f = _f()
    X = _uniform_sample(4)
    X.add(X[0])
    X.add(X[2])
    Y = f(X)
    assert Y.getSize() == 6
    assert list(Y[4]) == list(Y[0]) and list(Y[5]) == list(Y[2])
    assert linear_code() == 4
    assert f.fz_batch.n_cases == 4


def test_failure_raises_by_default(linear_code):
    f = _f()
    with pytest.raises(Exception, match="without output"):
        f([[0.95, 0.1], [0.1, 0.1]])


def test_failure_nan(linear_code):
    f = _f(on_failure="nan")
    Y = f([[0.95, 0.1], [0.1, 0.1]])
    assert all(v != v for v in Y[0])  # NaN
    assert list(Y[1]) == pytest.approx([0.3, 0.01])


def test_failed_status_with_outputs_is_a_failure(linear_code):
    # The code writes its outputs, then exits non-zero: fzr parses them but keeps the
    # failed status. They must not reach OpenTURNS as valid values.
    Path("calc.sh").write_bytes((Path("calc.sh").read_bytes().decode().replace(
        "if (a > 0.9) exit 1; ", "") + "exit 3\n").encode())
    with pytest.raises(Exception, match="failed or without output"):
        _f()([0.1, 0.2])
    Y = _f(on_failure="nan")([[0.1, 0.2], [0.3, 0.4]])
    assert all(v != v for y in Y for v in y)


def test_invalid_arguments():
    with pytest.raises(ValueError):
        bridge.fz_function("input.txt", MODEL, ["x1"], ["y"], on_failure="ignore")
    with pytest.raises(ValueError):
        bridge.fz_function("input.txt", MODEL, [], ["y"])


def test_copies_share_batch_numbering(linear_code):
    # OpenTURNS deep-copies the callable when cloning a Function: a copy must neither
    # restart at batch_0001 (fzr would rename the existing directory) nor lose counters.
    f = _f()
    f([0.1, 0.2])
    g = copy.deepcopy(f)
    g([0.3, 0.4])
    assert sorted(p.name for p in Path("results_ot").iterdir()) == ["batch_0001", "batch_0002"]


def test_batch_numbering_continues_on_disk(linear_code):
    _f()([0.1, 0.2])
    f = _f()  # new function object, same results_dir (e.g. a new Python session)
    f([0.3, 0.4])
    assert sorted(p.name for p in Path("results_ot").iterdir()) == ["batch_0001", "batch_0002"]


def test_reuse_reads_previous_batches(linear_code):
    f = _f(reuse=True)
    X = _uniform_sample(5)
    Y1 = f(X)
    assert linear_code() == 5
    Y2 = f(X)
    assert linear_code() == 5  # all from cache://results_ot/batch_*
    assert [list(y) for y in Y2] == [list(y) for y in Y1]


def test_reuse_with_default_calculators(linear_code):
    # calculators=None: fzr's default (aliases in .fz/calculators/) must still run behind
    # the cache of the previous batches.
    Path(".fz/calculators").mkdir(parents=True)
    Path(".fz/calculators/local.json").write_text('{"uri": "sh://bash calc.sh"}')
    f = _f(calculators=None, reuse=True)
    X = _uniform_sample(3)
    Y1 = f(X)
    assert linear_code() == 3
    Y2 = f(X)
    assert linear_code() == 3
    assert [list(y) for y in Y2] == [list(y) for y in Y1]


def test_openturns_algorithm_on_fz_function(linear_code):
    # End to end through an OpenTURNS algorithm: regression recovers y = x1 + 2*x2.
    f = _f()
    X = ot.LHSExperiment(ot.JointDistribution([ot.Uniform(0.0, 0.8)] * 2), 12).generate()
    Y = ot.MemoizeFunction(f)(X).getMarginal(0)
    algo = ot.LinearModelAlgorithm(X, Y)
    algo.run()
    coefs = algo.getResult().getCoefficients()
    assert list(coefs) == pytest.approx([0.0, 1.0, 2.0], abs=1e-9)


def test_sobol_demo_runs(tmp_path):
    r = subprocess.run(
        [sys.executable, str(EXAMPLE_DIR / "sobol_demo.py"), "--size", "20",
         "--workers", "4", "--workdir", str(tmp_path)],
        capture_output=True, text=True, timeout=300,
    )
    assert r.returncode == 0, r.stderr
    assert "100 fz cases" in r.stdout
