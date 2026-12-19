"""Tests for fz.export() / `fz export`: flat export of a results directory."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import fz
from fz.exporter import export


def _case(root: Path, name: str, variables=None, files=None, marker="info.txt"):
    d = root / name
    d.mkdir(parents=True)
    (d / ".fz_hash").write_text("# fz-hash v2\nabc  input.txt\n")
    if marker == "info.txt":
        lines = [f"input.{k}={v}" for k, v in (variables or {}).items()]
        (d / "info.txt").write_text("state=done\n" + "\n".join(lines) + "\n")
    for rel, content in (files or {"input.txt": f"{name} input", "output.txt": f"{name} output"}).items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    return d


@pytest.fixture
def results(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    _case(root, "x=1,y=2", {"x": 1, "y": 2})
    _case(root, "x=1.5,y=3", {"x": 1.5, "y": 3})
    (root / "manifest.json").write_text("{}")  # root files are not case files
    return root


def _ls(d: Path):
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() or p.is_symlink())


def test_default_name_is_case_prefix(results, tmp_path):
    out = tmp_path / "flat"
    df = export(results, out)
    assert _ls(out) == sorted(
        f"{c}_{f}" for c in ("x=1,y=2", "x=1.5,y=3")
        for f in (".fz_hash", "info.txt", "input.txt", "output.txt")
    )
    assert (out / "x=1,y=2_output.txt").read_text() == "x=1,y=2 output"
    assert not (out / "manifest.json").exists()
    assert list(df.columns[:4]) == ["case", "file", "source", "target"]
    assert len(df) == 8
    row = df[df.target == "x=1.5,y=3_input.txt"].iloc[0]
    assert row.source == "x=1.5,y=3/input.txt" and row.x == 1.5 and row.y == 3


def test_results_dir_untouched(results, tmp_path):
    before = _ls(results)
    export(results, tmp_path / "flat")
    assert _ls(results) == before


def test_custom_name_with_variables_and_format_spec(results, tmp_path):
    out = tmp_path / "flat"
    export(results, out, name="x{x:.2f}_y{y}_{name}", include="output.txt")
    assert _ls(out) == ["x1.00_y2_output.txt", "x1.50_y3_output.txt"]


def test_name_with_subdirectories_and_index(results, tmp_path):
    out = tmp_path / "flat"
    export(results, out, name="{stem}/case{index:03d}{ext}", include=["input.txt", "output.txt"])
    assert _ls(out) == [
        "input/case000.txt", "input/case001.txt", "output/case000.txt", "output/case001.txt",
    ]
    assert (out / "output" / "case001.txt").read_text() == "x=1.5,y=3 output"


def test_include_exclude(results, tmp_path):
    out = tmp_path / "flat"
    df = export(results, out, exclude=[".fz_hash", "info.txt"])
    assert sorted(df.file.unique()) == ["input.txt", "output.txt"]
    df = export(results, tmp_path / "flat2", include="*.txt", exclude="info.txt")
    assert sorted(df.file.unique()) == ["input.txt", "output.txt"]


def test_case_subdirectories_kept_in_file(tmp_path):
    root = tmp_path / "results"
    _case(root, "case_0", {"a": 1}, files={"mesh/m.msh": "mesh", "input.txt": "i"})
    out = tmp_path / "flat"
    export(root, out, exclude=[".fz_hash", "info.txt"])
    assert _ls(out) == ["case_0_input.txt", "case_0_mesh/m.msh"]
    out2 = tmp_path / "flat2"
    export(root, out2, name="{case}_{name}", exclude=[".fz_hash", "info.txt"])
    assert _ls(out2) == ["case_0_input.txt", "case_0_m.msh"]


def test_collision_is_an_error_and_writes_nothing(results, tmp_path):
    out = tmp_path / "flat"
    with pytest.raises(ValueError, match="maps two files"):
        export(results, out, name="{file}")
    assert not out.exists()


def test_existing_target_needs_overwrite(results, tmp_path):
    out = tmp_path / "flat"
    export(results, out, include="output.txt")
    (out / "x=1,y=2_output.txt").write_text("old")
    with pytest.raises(FileExistsError):
        export(results, out, include="output.txt")
    assert (out / "x=1,y=2_output.txt").read_text() == "old"
    export(results, out, include="output.txt", overwrite=True)
    assert (out / "x=1,y=2_output.txt").read_text() == "x=1,y=2 output"


def test_dry_run_writes_nothing(results, tmp_path):
    out = tmp_path / "flat"
    df = export(results, out, dry_run=True)
    assert len(df) == 8
    assert not out.exists()


def test_unknown_placeholder(results, tmp_path):
    with pytest.raises(ValueError, match="Unknown placeholder"):
        export(results, tmp_path / "flat", name="{z}_{file}")


@pytest.mark.parametrize("name", ["../{file}", "/abs/{file}", "{}", "{0}", "{case", "a/../../{file}"])
def test_unsafe_or_invalid_templates(results, tmp_path, name):
    with pytest.raises(ValueError):
        export(results, tmp_path / "flat", name=name)
    assert not (tmp_path / "flat").exists()


def test_string_values_cannot_escape_export_dir(tmp_path):
    root = tmp_path / "results"
    _case(root, "case_0", {"s": "../../evil"}, files={"o.txt": "o"})
    out = tmp_path / "flat"
    export(root, out, name="{s}_{name}", include="o.txt")
    assert _ls(out) == ["..%2F..%2Fevil_o.txt"]


def test_variables_from_cases_csv_and_directory_name(tmp_path):
    root = tmp_path / "results"
    _case(root, "case_0", marker=None, files={"o.txt": "0"})
    _case(root, "case_1", marker=None, files={"o.txt": "1"})
    (root / "cases.csv").write_text("case,x\ncase_0,10\ncase_1,20\n")
    out = tmp_path / "flat"
    export(root, out, name="x{x}.txt", include="o.txt")
    assert _ls(out) == ["x10.txt", "x20.txt"]

    root2 = tmp_path / "compiled"
    _case(root2, "a=1,b=x%2Fy", marker=None, files={"i.txt": "i"})
    df = export(root2, tmp_path / "flat2", name="{a}_{name}", include="i.txt")
    assert df.iloc[0].b == "x/y"
    assert _ls(tmp_path / "flat2") == ["1_i.txt"]


def test_nested_cases_fzd_layout(tmp_path):
    root = tmp_path / "analysis"
    _case(root / "iter001", "case_0", {"x": 1}, files={"o.txt": "a"})
    _case(root / "iter002", "case_0", {"x": 2}, files={"o.txt": "b"})
    out = tmp_path / "flat"
    export(root, out, include="o.txt")
    assert _ls(out) == ["iter001_case_0_o.txt", "iter002_case_0_o.txt"]


def test_single_case_at_root(tmp_path):
    root = _case(tmp_path, "single", {}, files={"o.txt": "a"})
    out = tmp_path / "flat"
    export(root, out, include="o.txt")
    assert _ls(out) == ["single_o.txt"]


def test_export_dir_inside_results_is_skipped(results):
    out = results / "flat"
    export(results, out)
    df = export(results, out, overwrite=True)
    assert len(df) == 8
    assert not any(t.startswith("flat") for t in df.source)


def test_export_dir_containing_results_rejected(results, tmp_path):
    with pytest.raises(ValueError):
        export(results, results)
    with pytest.raises(ValueError):
        export(results, tmp_path)


def test_bad_arguments(results, tmp_path):
    with pytest.raises(FileNotFoundError):
        export(tmp_path / "missing", tmp_path / "flat")
    with pytest.raises(ValueError, match="mode"):
        export(results, tmp_path / "flat", mode="move")
    with pytest.raises(TypeError):
        export(results, tmp_path / "flat", include=3)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_symlink_mode(results, tmp_path):
    out = tmp_path / "flat"
    export(results, out, mode="symlink", include="output.txt")
    link = out / "x=1,y=2_output.txt"
    assert link.is_symlink()
    assert link.resolve() == (results / "x=1,y=2" / "output.txt").resolve()


def test_exported_in_public_api():
    assert fz.export is export
    assert "export" in fz.__all__


def test_export_after_real_fzc_and_fzr(tmp_path):
    (tmp_path / "input.txt").write_text("a=$x b=$y\n")
    model = {"varprefix": "$", "output": {"v": "cat res.txt"}}
    variables = {"x": [1, 2], "y": 3}
    os.chdir(tmp_path)
    fz.fzc("input.txt", variables, model, output_dir="compiled")
    fz.fzr("input.txt", variables, model, calculators="sh://cat > res.txt",
           results_dir="res_index", case_naming="index")
    fz.fzr("input.txt", variables, model, calculators="sh://cat > res.txt",
           results_dir="res_path")

    export("compiled", "flat_c", exclude=".fz_hash")
    assert _ls(tmp_path / "flat_c") == ["x=1,y=3_input.txt", "x=2,y=3_input.txt"]
    assert (tmp_path / "flat_c" / "x=2,y=3_input.txt").read_text() == "a=2 b=3\n"

    df = export("res_index", "flat_i", name="x{x}_{name}", include="res.txt")
    assert _ls(tmp_path / "flat_i") == ["x1_res.txt", "x2_res.txt"]
    assert sorted(df.case) == ["case_0", "case_1"]

    df = export("res_path", "flat_p", include=["input.txt", "res.txt", "out.txt", "log.txt"])
    assert set(df.target) == {f"x={x},y=3_{f}" for x in (1, 2)
                              for f in ("input.txt", "res.txt", "out.txt", "log.txt")}
    assert (tmp_path / "flat_p" / "x=1,y=3_res.txt").read_text() == "a=1 b=3\n"
    # fzo still reads the untouched results directory
    assert sorted(fz.fzo("res_path/*", model)["v"]) == ["a=1 b=3", "a=2 b=3"]


def _run_cli(*args, cwd):
    return subprocess.run(
        [sys.executable, "-c", "import sys; from fz.cli import main; sys.exit(main())", *args],
        capture_output=True, text=True, cwd=cwd,
    )


def test_cli_export(results, tmp_path):
    r = _run_cli("export", str(results), str(tmp_path / "flat"), "--name", "{x}-{y}-{name}",
                 "--include", "output.txt", "--format", "json", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert sorted(d["target"] for d in data) == ["1-2-output.txt", "1.5-3-output.txt"]
    assert _ls(tmp_path / "flat") == ["1-2-output.txt", "1.5-3-output.txt"]


def test_cli_export_flags_dry_run_exclude_and_errors(results, tmp_path):
    r = _run_cli("export", "-r", str(results), "-o", str(tmp_path / "flat"), "--dry_run",
                 "--exclude", ".fz_hash", "--exclude", "info.txt", "-f", "json", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert {d["file"] for d in json.loads(r.stdout)} == {"input.txt", "output.txt"}
    assert not (tmp_path / "flat").exists()

    r = _run_cli("export", str(results), str(tmp_path / "flat"), "--name", "{file}", cwd=tmp_path)
    assert r.returncode == 1 and "maps two files" in r.stderr

    assert _run_cli("export", str(results), str(tmp_path / "flat"), cwd=tmp_path).returncode == 0
    r = _run_cli("export", str(results), str(tmp_path / "flat"), cwd=tmp_path)
    assert r.returncode == 1 and "already exists" in r.stderr
    r = _run_cli("export", str(results), str(tmp_path / "flat"), "--overwrite", cwd=tmp_path)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_cli_export_symlink(results, tmp_path):
    r = _run_cli("export", str(results), str(tmp_path / "flat"), "--symlink",
                 "--include", "output.txt", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "flat" / "x=1,y=2_output.txt").is_symlink()


def test_target_is_existing_directory(results, tmp_path):
    out = tmp_path / "flat"
    (out / "x=1,y=2_output.txt").mkdir(parents=True)
    with pytest.raises(FileExistsError, match="directory"):
        export(results, out, overwrite=True)
    assert _ls(out) == []


def test_symlink_mode_works_on_every_platform(results, tmp_path):
    """--symlink never fails for lack of symlink support: it falls back per file."""
    out = tmp_path / "flat"
    df = export(results, out, mode="symlink", include="output.txt")
    assert set(df.method) <= {"symlink", "hardlink", "copy"}
    assert (out / "x=1,y=2_output.txt").read_text() == "x=1,y=2 output"


def test_symlink_falls_back_to_hardlink(results, tmp_path, monkeypatch):
    def no_symlink(*a, **k):
        raise OSError("symbolic link privilege not held")

    monkeypatch.setattr(os, "symlink", no_symlink)
    out = tmp_path / "flat"
    df = export(results, out, mode="symlink", include="output.txt")
    assert list(df.method) == ["hardlink", "hardlink"]
    dst = out / "x=1,y=2_output.txt"
    assert not dst.is_symlink()
    assert os.path.samefile(dst, results / "x=1,y=2" / "output.txt")


def test_symlink_falls_back_to_copy(results, tmp_path, monkeypatch):
    def fail(*a, **k):
        raise OSError("not supported")

    monkeypatch.setattr(os, "symlink", fail)
    monkeypatch.setattr(os, "link", fail)
    out = tmp_path / "flat"
    df = export(results, out, mode="symlink", include="output.txt")
    assert list(df.method) == ["copy", "copy"]
    dst = out / "x=1,y=2_output.txt"
    assert dst.read_text() == "x=1,y=2 output"
    assert not os.path.samefile(dst, results / "x=1,y=2" / "output.txt")


def test_fallback_is_reported(results, tmp_path, monkeypatch):
    fz_export = sys.modules["fz.exporter"]
    messages = []
    monkeypatch.setattr(fz_export, "log_warning", messages.append)
    monkeypatch.setattr(os, "symlink", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    export(results, tmp_path / "flat", mode="symlink", include="output.txt")
    assert any("2 file(s): hardlink used instead" in m for m in messages)


def test_method_column(results, tmp_path):
    df = export(results, tmp_path / "flat", include="output.txt")
    assert list(df.method) == ["copy", "copy"]
    df = export(results, tmp_path / "dry", mode="symlink", dry_run=True)
    assert set(df.method) == {"symlink"}
    assert list(df.columns[:5]) == ["case", "file", "source", "target", "method"]


def test_default_is_copy_not_link(results, tmp_path):
    """Copies by default (Python and CLI); links only with mode="symlink" / --symlink."""
    import inspect

    assert inspect.signature(export).parameters["mode"].default == "copy"
    out = tmp_path / "flat"
    df = export(results, out, include="output.txt")
    assert set(df.method) == {"copy"}
    r = _run_cli("export", str(results), str(tmp_path / "flat_cli"), "--include", "output.txt",
                 "-f", "json", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert {d["method"] for d in json.loads(r.stdout)} == {"copy"}
    for d in (out, tmp_path / "flat_cli"):
        for p in d.iterdir():
            assert p.is_file() and not p.is_symlink()
            src = results / p.name.split("_", 1)[0] / "output.txt"
            assert not os.path.samefile(p, src)
