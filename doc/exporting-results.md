# Exporting Results to a Flat Directory

`fzr`, `fzc` and `fzd` store each case in its own directory (see "Output Structure" in
[Overview](overview.md)). `fz export` (Python: `fz.export()`) copies the files of every case
into **one** directory and renames them after a template, by default `{case}_{file}`:

```text
results/                              export/
├── x=1,y=2/input.txt          ->     ├── x=1,y=2_input.txt
├── x=1,y=2/output.txt         ->     ├── x=1,y=2_output.txt
├── x=1,y=3/input.txt          ->     ├── x=1,y=3_input.txt
└── ...                               └── ...
```

The results directory is only read. Calculations still run in one directory per case, and
`fzo`, `cache://` and resuming keep using the original layout. Export once the study is done.

## Usage

```bash
fz export results flat                    # results/<case>/<file> -> flat/<case>_<file>
fz export results flat --exclude .fz_hash --exclude info.txt
fz export results flat --name '{x}_{y}_{name}' --include output.txt
fz export results flat --name '{stem}/case{index:03d}{ext}'   # one folder per file name
fz export results flat --dry_run --format json                # show the mapping only
```

```python
import fz

df = fz.export("results", "flat", name="x{x:.2f}_{name}", include="output.txt")
print(df[["case", "source", "target"]])
```

| Python | CLI | Default | Meaning |
|--------|-----|---------|---------|
| `results_dir` | 1st positional, `--results_dir`/`-r` | `"results"` | Directory written by `fzr`, `fzc` (`output_dir`) or `fzd` (`analysis_dir`) |
| `export_dir` | 2nd positional, `--export_dir`/`-o` | `"export"` | Destination, created if needed |
| `name` | `--name`/`-n` | `"{case}_{file}"` | Template of each file's path in `export_dir` (below) |
| `include` | `--include` (repeatable) | all files | Glob pattern(s), matched against the file's path in its case and its base name |
| `exclude` | `--exclude` (repeatable) | none | Glob pattern(s) to skip; applied after `include` |
| `mode` | `--symlink` | `"copy"` | `"copy"`, or `"symlink"`: links instead of copies (see [Links instead of copies](#links-instead-of-copies)) |
| `overwrite` | `--overwrite` | `False` | Replace existing files in `export_dir` |
| `dry_run` | `--dry_run` | `False` | Return the mapping, write nothing |

It returns a DataFrame with one row per file: `case`, `file`, `source` (relative to
`results_dir`), `target` (relative to `export_dir`), `method` (`copy`, `symlink` or
`hardlink`: what was done for that file), then the case variables. The CLI prints
it in the format given by `--format` (`json`, `csv`, `html`, `markdown`, `table`).

## Name template

`name` uses Python `str.format` syntax. The placeholders are:

| Placeholder | Value for `results/x=1,y=2/sub/out.dat` |
|-------------|------------------------------------------|
| `{case}` | `x=1,y=2`: the case directory relative to `results_dir`, `/` replaced by `_` (`iter001_case_0` for `fzd`) |
| `{index}` | Case number from 0, in sorted order of the case directories |
| `{file}` | `sub/out.dat`: path inside the case directory (sub-directories kept) |
| `{name}` | `out.dat` |
| `{stem}` | `out` |
| `{ext}` | `.dat` (with the dot; empty when there is none) |
| `{x}`, `{y}`, ... | Value of each input variable of the case |

- Format specs apply: `{index:03d}`, `{x:.3f}`. Variable values are read as numbers when
  possible, so numeric specs work on them.
- A `/` in the template creates sub-directories in `export_dir`. A template that gives an
  absolute path or a `..` segment is refused.
- A variable whose name is one of the placeholders above is hidden by the placeholder (a
  warning is logged).
- In text values, characters that are not safe in a file name (`/`, `\`, `:`, ...) are
  percent-encoded, as in case directory names.

Variable values come from the case's `info.txt` (`fzr`), else from `cases.csv` at the root
(`case_naming="hash"` or `"index"`), else from the directory name (`x=1,y=2`, as `fzc`
writes it). With `fzc` output and hash or index naming, there are no variables: use
`{case}` or `{index}`.

## What is exported

- A case is any directory holding a `.fz_hash` or an `info.txt` file. Its sub-directories
  belong to the case. Cases nested deeper (`fzd`: `analysis/iter001/case_0`) are found too.
  If `results_dir` is itself a case, `{case}` is its base name.
- Files at the root of `results_dir` (`manifest.json`, `ro-crate-metadata.json`,
  `cases.csv`) are not exported.
- All files of a case are exported, the fz files (`.fz_hash`, `info.txt`, `log.txt`,
  `history.txt`, `out.txt`, `err.txt`) included. Use `--exclude` to leave them out.
- If `export_dir` is inside `results_dir`, it is skipped. It may not contain `results_dir`.

## Links instead of copies

`--symlink` (Python: `mode="symlink"`) avoids duplicating large outputs. For each file, fz
tries in this order:

1. a **symbolic link** to the absolute path of the file in `results_dir`;
2. if that fails, a **hard link**: on Windows without the symlink privilege (Developer
   Mode or administrator), or on a file system without symbolic links;
3. if that fails too, a **copy**: `export_dir` on another file system or drive, or a
   network share without links.

A warning gives the number of files that fell back, and the `method` column tells, per
file, what was done. The export never fails for lack of link support.

Consequences:

- Symbolic links break if `results_dir` is moved or deleted. Since they are absolute,
  moving `export_dir` alone is fine.
- A hard link is the same file under two names: it survives deleting `results_dir`, but
  editing the exported file in place also changes the result file. Treat exported files as
  read-only.
- Tools that do not follow symbolic links (some archivers, `rsync` without `-L`) copy the
  links, not the data.

## Safety checks

All targets are computed before anything is written. Nothing is written when:

- two files map to the same target, for example with `--name '{file}'` (add `{case}` or
  `{index}`);
- a target already exists and `--overwrite` is not given;
- the template has an unknown placeholder (the message lists the available ones) or gives
  a path outside `export_dir`.
