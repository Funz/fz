#!/usr/bin/env python3
"""Sobol' indices of the Ishigami function, computed by OpenTURNS, each case run by fz.

The "simulation code" is a bash/awk script reading an fz-templated input file, so the
whole fz chain (templating, sh:// calculators in parallel, output parsing) is exercised.
Replace the model, input file and calculators to apply it to a real code.

    python examples/openturns/sobol_demo.py --size 200 --workers 4
"""
import argparse
import math
import os
import sys
import tempfile
from pathlib import Path

import openturns as ot

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fz_openturns import fz_function  # noqa: E402

INPUT = "x1 = ${x1}\nx2 = ${x2}\nx3 = ${x3}\n"
CODE = r"""#!/bin/bash
awk -F= '/^x1/{a=$2} /^x2/{b=$2} /^x3/{c=$2}
  END{printf "y = %.15g\n", sin(a) + 7*sin(b)^2 + 0.1*c^4*sin(a)}' input.txt > output.txt
"""
MODEL = {
    "varprefix": "$",
    "delim": "{}",
    "output": {"y": "grep '^y = ' output.txt | cut -d= -f2"},
}


def ishigami_exact():
    a, b = 7.0, 0.1
    v1 = 0.5 * (1 + b * math.pi**4 / 5) ** 2
    v2 = a**2 / 8
    v13 = b**2 * math.pi**8 * (1 / 18 - 1 / 50)
    v = v1 + v2 + v13
    return [v1 / v, v2 / v, 0.0], [(v1 + v13) / v, v2 / v, v13 / v]


def main(size=200, workers=4, workdir=None):
    workdir = Path(workdir or tempfile.mkdtemp(prefix="fz_ot_"))
    workdir.mkdir(parents=True, exist_ok=True)
    os.chdir(workdir)
    Path("input.txt").write_text(INPUT)
    Path("ishigami.sh").write_bytes(CODE.encode())  # LF line endings, also on Windows

    f = fz_function("input.txt", MODEL, ["x1", "x2", "x3"], ["y"],
                    calculators=["sh://bash ishigami.sh"] * workers)

    marginal = ot.Uniform(-math.pi, math.pi)
    dist = ot.JointDistribution([marginal] * 3)
    ot.RandomGenerator.SetSeed(0)
    X = ot.SobolIndicesExperiment(dist, size).generate()  # size * (d + 2) points
    Y = f(X)                                               # one fzr call for all of them
    sa = ot.MartinezSensitivityAlgorithm(X, Y, size)

    s1, st = ishigami_exact()
    print(f"{f.fz_batch.n_cases} fz cases in {workdir}")
    print(f"{'':4s}{'S1':>8s}{'exact':>8s}{'ST':>8s}{'exact':>8s}")
    for i, name in enumerate(f.getInputDescription()):
        print(f"{name:4s}{sa.getFirstOrderIndices()[i]:8.3f}{s1[i]:8.3f}"
              f"{sa.getTotalOrderIndices()[i]:8.3f}{st[i]:8.3f}")
    return sa


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", type=int, default=200, help="base sample size (size * 5 cases)")
    p.add_argument("--workers", type=int, default=4, help="parallel sh:// calculators")
    p.add_argument("--workdir", default=None, help="working directory (default: temp)")
    a = p.parse_args()
    main(a.size, a.workers, a.workdir)
