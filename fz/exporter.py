"""
Export a results directory to a flat layout: ``fz export`` / ``fz.export()``.

fzr and fzc write one sub-directory per case (``results/x=1,y=2/input.txt``).
``export`` copies (or links) every file of every case into a single directory,
renaming it after a template (default ``{case}_{file}``)::

    results/x=1,y=2/input.txt   ->  export/x=1,y=2_input.txt
    results/x=1,y=2/output.txt  ->  export/x=1,y=2_output.txt

The results directory is only read: execution, caching (``cache://``) and
``fzo`` keep working on it unchanged.
"""
import fnmatch
import os
import re
import shutil
import string
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union
from urllib.parse import unquote

from .helpers import (
    _cast_manifest_value,
    _encode_case_name_part,
    read_case_naming_manifest,
)
from .logging import log_info, log_warning

# Files fz writes in every case directory (fzc writes .fz_hash, fzr also info.txt)
CASE_MARKERS = (".fz_hash", "info.txt")

# Placeholders provided by export itself; they take precedence over variables
RESERVED_FIELDS = ("case", "index", "file", "name", "stem", "ext")

DEFAULT_NAME = "{case}_{file}"

EXPORT_MODES = ("copy", "symlink")


def _is_case_dir(path: Path) -> bool:
    return any((path / m).is_file() for m in CASE_MARKERS)


def _find_case_dirs(root: Path, skip: Optional[Path]) -> List[Path]:
    """Case directories under root, in sorted order.

    A case directory holds a ``.fz_hash`` or ``info.txt`` file. Its own
    sub-directories belong to the case and are not searched for further cases.
    This covers fzc/fzr layouts (``root/<case>``), fzd layouts
    (``root/iter001/<case>``) and a single case written directly in ``root``.
    """
    if _is_case_dir(root):
        return [root]
    cases = []
    for dirpath, dirnames, _ in os.walk(root):
        current = Path(dirpath)
        dirnames.sort()
        kept = []
        for d in dirnames:
            sub = current / d
            if skip is not None and sub.resolve() == skip:
                continue
            if _is_case_dir(sub):
                cases.append(sub)
            else:
                kept.append(d)
        dirnames[:] = kept
    return sorted(cases, key=lambda p: p.relative_to(root).as_posix())


def _case_variables(case_dir: Path) -> Dict:
    """Variable values of a case: info.txt, then cases.csv, then the directory name."""
    info = case_dir / "info.txt"
    if info.is_file():
        values = {}
        for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("input.") and "=" in line:
                key, val = line[len("input."):].split("=", 1)
                values[key] = _cast_manifest_value(val)
        if values:
            return values
    manifest = read_case_naming_manifest(case_dir.parent)
    if manifest and case_dir.name in manifest:
        return dict(manifest[case_dir.name])
    values = {}
    for part in case_dir.name.split(","):
        if "=" not in part:
            return {}
        key, val = part.split("=", 1)
        values[unquote(key)] = _cast_manifest_value(unquote(val))
    return values


def _template_fields(name: str) -> List[str]:
    try:
        parsed = list(string.Formatter().parse(name))
    except ValueError as e:
        raise ValueError(f"Invalid name template {name!r}: {e}")
    fields = []
    for _, field, _, _ in parsed:
        if field is None:
            continue
        if field == "" or field.isdigit():
            raise ValueError(
                f"Invalid name template {name!r}: placeholders must be named, e.g. {{case}}"
            )
        fields.append(re.split(r"[.\[]", field, maxsplit=1)[0])
    return fields


def _matches(rel: str, patterns: Sequence[str]) -> bool:
    base = rel.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(rel, p) or fnmatch.fnmatchcase(base, p) for p in patterns)


def _safe_target(export_dir: Path, rel_name: str, template: str) -> Path:
    parts = Path(rel_name).parts
    if not rel_name or Path(rel_name).is_absolute() or rel_name.startswith(("/", "\\")) \
            or any(p in ("..", "") for p in parts):
        raise ValueError(
            f"Name template {template!r} gives {rel_name!r}, which is not a relative path "
            f"inside the export directory"
        )
    return export_dir / Path(rel_name)


def _link(src: Path, dst: Path) -> str:
    """Link dst to src: symbolic link if possible, else hard link, else copy.

    Returns the method used: "symlink", "hardlink" or "copy". Symbolic links fail
    on Windows without the symlink privilege (Developer Mode) and on some file
    systems; hard links fail across file systems and on some network shares.
    """
    try:
        os.symlink(src, dst)
        return "symlink"
    except (OSError, NotImplementedError):
        pass
    try:
        os.link(src, dst)
        return "hardlink"
    except (OSError, NotImplementedError, AttributeError):
        pass
    shutil.copy2(src, dst)
    return "copy"


def _as_list(value, arg: str) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
        return list(value)
    raise TypeError(f"{arg} must be a string or a list of strings, got {type(value).__name__}")


def export(
    results_dir: Union[str, Path] = "results",
    export_dir: Union[str, Path] = "export",
    name: str = DEFAULT_NAME,
    include: Optional[Union[str, List[str]]] = None,
    exclude: Optional[Union[str, List[str]]] = None,
    mode: str = "copy",
    overwrite: bool = False,
    dry_run: bool = False,
):
    """
    Export the files of every case of a results directory into one flat directory.

    Args:
        results_dir: Directory written by fzr, fzc (output_dir) or fzd (analysis_dir).
                  A case is any directory holding a ``.fz_hash`` or ``info.txt`` file.
        export_dir: Destination directory (created if needed).
        name: Template of each exported file's path, relative to export_dir, in
              ``str.format`` syntax. Placeholders:
              ``{case}`` case directory path relative to results_dir, ``/`` replaced
              by ``_`` (``x=1,y=2``, ``case_003``, ``iter001_case_000``);
              ``{index}`` 0-based case number (sorted order);
              ``{file}`` file path relative to the case directory (keeps sub-directories);
              ``{name}``, ``{stem}``, ``{ext}`` its base name, base name without the
              last suffix, and that suffix (with the dot);
              ``{<variable>}`` any input variable of the case (from info.txt, cases.csv
              or the directory name). Format specs work: ``{index:03d}``, ``{x:.2f}``.
              A ``/`` in the template creates sub-directories. Default ``{case}_{file}``.
        include: Glob pattern(s); only files whose relative path or base name match
                 one of them are exported (default: all files).
        exclude: Glob pattern(s) of files to skip (e.g. ``".fz_hash"``).
        mode: ``"copy"`` (default) or ``"symlink"``: absolute symbolic links to the
              results when possible, else hard links (same file, no extra space;
              changing one changes the other), else copies, per file. A warning
              tells how many files fell back; the ``method`` column says which.
        overwrite: Replace existing files in export_dir (default False: an existing
                   target is an error and nothing is written).
        dry_run: Compute and return the mapping without writing anything.

    Returns:
        pandas DataFrame, one row per exported file, columns ``case``, ``file``,
        ``source``, ``target`` (paths relative to results_dir and export_dir),
        ``method`` (``"copy"``, ``"symlink"`` or ``"hardlink"``; with dry_run, the
        requested mode), then the case variables.

    Raises:
        TypeError: If arguments have invalid types
        ValueError: Invalid template or mode, unknown placeholder, unsafe target, or
                    two files mapped to the same target
        FileNotFoundError: If results_dir doesn't exist
        FileExistsError: If a target exists and overwrite is False
    """
    import pandas as pd

    if not isinstance(results_dir, (str, Path)):
        raise TypeError(f"results_dir must be a string or Path, got {type(results_dir).__name__}")
    if not isinstance(export_dir, (str, Path)):
        raise TypeError(f"export_dir must be a string or Path, got {type(export_dir).__name__}")
    if not isinstance(name, str):
        raise TypeError(f"name must be a string, got {type(name).__name__}")
    if mode not in EXPORT_MODES:
        raise ValueError(f"mode must be one of {', '.join(EXPORT_MODES)}, got {mode!r}")
    include = _as_list(include, "include")
    exclude = _as_list(exclude, "exclude")

    root = Path(results_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Results directory not found: {results_dir}")
    dest = Path(export_dir).resolve()
    if dest == root:
        raise ValueError("export_dir must differ from results_dir")
    if root.is_relative_to(dest):
        raise ValueError("export_dir must not contain results_dir")

    fields = _template_fields(name)
    case_dirs = _find_case_dirs(root, skip=dest)
    if not case_dirs:
        log_warning(f"No case directory (with .fz_hash or info.txt) found in {results_dir}")

    rows = []
    shadowed = set()
    for index, case_dir in enumerate(case_dirs):
        case = root.name if case_dir == root else case_dir.relative_to(root).as_posix().replace("/", "_")
        variables = _case_variables(case_dir)
        shadowed |= set(variables) & set(RESERVED_FIELDS)
        safe_vars = {
            k: (_encode_case_name_part(v) if isinstance(v, str) else v)
            for k, v in variables.items()
        }
        for dirpath, dirnames, filenames in os.walk(case_dir):
            dirnames.sort()
            if Path(dirpath).resolve() == dest:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if (Path(dirpath) / d).resolve() != dest]
            for fn in sorted(filenames):
                src = Path(dirpath) / fn
                rel = src.relative_to(case_dir).as_posix()
                if include and not _matches(rel, include):
                    continue
                if exclude and _matches(rel, exclude):
                    continue
                values = dict(safe_vars)
                values.update(
                    case=case, index=index, file=rel, name=fn,
                    stem=Path(fn).stem, ext=Path(fn).suffix,
                )
                missing = [f for f in fields if f not in values]
                if missing:
                    available = sorted(set(RESERVED_FIELDS) | set(variables))
                    raise ValueError(
                        f"Unknown placeholder(s) {missing} in name template {name!r} for case "
                        f"{case!r}; available: {available}"
                    )
                try:
                    rel_name = name.format(**values)
                except (ValueError, TypeError, IndexError, AttributeError, KeyError) as e:
                    raise ValueError(f"Cannot apply name template {name!r} to case {case!r}: {e}")
                target = _safe_target(dest, rel_name, name)
                rows.append({
                    "case": case,
                    "file": rel,
                    "source": src.relative_to(root).as_posix(),
                    "target": target.relative_to(dest).as_posix(),
                    "method": mode,
                    **variables,
                    "_src": src,
                    "_dst": target,
                })

    if shadowed:
        log_warning(
            f"Variable(s) {sorted(shadowed)} share a name with export placeholders; "
            f"the placeholders win in the name template"
        )

    # Collisions are checked before anything is written
    seen = {}
    for row in rows:
        key = os.path.normcase(str(row["_dst"]))
        if key in seen:
            raise ValueError(
                f"Name template {name!r} maps two files to {row['target']!r}: "
                f"{seen[key]!r} and {row['source']!r}. Add {{case}} or {{index}} "
                f"(and {{file}}) to the template."
            )
        seen[key] = row["source"]
        if not dry_run and row["_dst"].is_dir() and not row["_dst"].is_symlink():
            raise FileExistsError(f"{row['_dst']} exists and is a directory")
        if not dry_run and not overwrite and (row["_dst"].exists() or row["_dst"].is_symlink()):
            raise FileExistsError(
                f"{row['_dst']} already exists (use overwrite=True / --overwrite)"
            )

    if not dry_run:
        for row in rows:
            dst = row["_dst"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.is_symlink() or dst.is_file():
                dst.unlink()
            if mode == "symlink":
                row["method"] = _link(row["_src"], dst)
            else:
                shutil.copy2(row["_src"], dst)
        if mode == "symlink":
            fallback = {}
            for row in rows:
                if row["method"] != "symlink":
                    fallback[row["method"]] = fallback.get(row["method"], 0) + 1
            if fallback:
                log_warning(
                    "Symbolic links not available for "
                    + ", ".join(f"{n} file(s): {m} used instead" for m, n in sorted(fallback.items()))
                )
        log_info(f"Exported {len(rows)} file(s) from {len(case_dirs)} case(s) to {dest}")

    for row in rows:
        del row["_src"], row["_dst"]
    if not rows:
        return pd.DataFrame(columns=["case", "file", "source", "target", "method"])
    return pd.DataFrame(rows)
