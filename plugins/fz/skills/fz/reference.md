# fz reference

Condensed reference for the fz Python API, CLI, file formats, and configuration.
Workflow guidance is in [SKILL.md](SKILL.md).

## Python API

```python
import fz
```

### fz.fzi — parse input, discover variables

```python
fz.fzi(input_path: str, model: str | dict, input_static: list[str] = None) -> dict
```

Returns a dict whose keys are the variables, formulas, and static objects found in
`input_path` (file or directory); variable values are `None` (or their `~default`).
`input_static` entries (see `fz.fzr` below) are never scanned for variables.

### fz.fzc — compile input files

```python
fz.fzc(input_path: str, input_variables: dict, model: str | dict,
       output_dir: str = "output", input_static: list[str] = None) -> None
```

Substitutes variables and evaluates formulas. Whenever the input declares variables,
the result goes to one sub-directory per case, `output_dir/var1=val1,var2=val2,.../`, even
when every value is a scalar (one case → one sub-directory); lists produce one
sub-directory per combination. An existing `output_dir` is renamed with a timestamp
suffix first. To parse outputs of a compiled case, point `fzo` at the case sub-directory
or a glob (`output_dir/*`), not at `output_dir` itself.

### fz.fzo — parse output files

```python
fz.fzo(output_path: str, model: str | dict) -> pandas.DataFrame
```

Runs each `model["output"]` command in every directory matched by `output_path` (plain
path or glob like `results/*`). Returns one row per directory, plus an `_output_error`
column describing outputs that could not be parsed. Directory names following
`key=val,key=val` are parsed back into variable columns; if they don't follow that
pattern (e.g. `fzr` ran with `case_naming="hash"`/`"index"`), `fzo` reads `cases.csv`
(a single manifest `fzr` writes at the results root mapping each case directory to its
variables) instead, falling back to each case's own `info.txt`
(`input.<var>=<value>` lines) if the manifest is missing or incomplete.
Results are auto-cast (int,
float, list, dict) when possible. An output entry may resolve to a **list** (vector
output: time series, per-node profile, ...) via `python://grep(..., all=True)`,
`csv_file(column=...)`, `hdf5_file(dataset=...)`, `jq://`/`yq://` filters selecting an
array, `xpath://` matching several nodes, or a plain shell command printing a JSON
array; `fzr`/`fzo` store the full list per case, unmodified (cases may have
different-length vectors). Note: the plain-shell-command form still simplifies a
single-element array to its scalar (`echo '[42]'` → `42`) for backward compatibility;
the other forms never do.

### fz.fzr — run a parametric study

```python
fz.fzr(input_path: str,
       input_variables: dict | pandas.DataFrame,
       model: str | dict,
       results_dir: str = "results",
       calculators: str | list[str] = None,   # default "sh://"
       callbacks: dict = None,
       timeout: int = None,
       case_naming: str = None,               # "path" (default), "hash", "index"
       input_static: list[str] = None) -> pandas.DataFrame
```

- dict `input_variables` ⇒ factorial (Cartesian product); DataFrame ⇒ one case per row.
- **Pass `calculators=` and `results_dir=` by keyword**: `results_dir` is the 4th
  positional parameter; `fzr(path, vars, model, "sh://bash run.sh")` raises
  `ValueError: results_dir looks like a calculator URI`.
- Returns a DataFrame: variable columns + output columns + `status` (`done`, `failed`,
  `error`, `timeout`, `interrupted`; a cache hit is `done` with a `cache://...`
  `calculator`; a run without parsable outputs stays `done` with `Missing output: ...`
  in `error`), `calculator`, `error`, `command`.
- `case_naming` controls each case's result/temp subdirectory name: `"path"`
  (`var1=val1,var2=val2,...`, default, but can exceed filesystem filename length
  limits with many variables - unsafe characters in a key/value are percent-encoded
  in the directory name only; `info.txt`/`cases.csv` keep the original value),
  `"hash"` (short content hash, always short/stable), or
  `"index"` (`case_<i>`). With `"hash"`/`"index"`, a single `cases.csv` manifest is
  written at the results root (case dir name → variables); each case's own `info.txt`
  also has them, as a fallback. Defaults to the `FZ_CASE_NAMING` env var, or `"path"`.
- `input_static`: files identical across every case (a shared weather CSV, a large
  reference dataset), never templated, never re-hashed per case. Absolute path entries
  are assumed already present at that path on the calculator too (no copy/symlink/
  transfer, just hashed once for cache busting); relative entries (resolved against
  cwd at call time, identified by basename) are symlinked into every case directory and
  explicitly transferred to `ssh://`/`slurm://` (remote)/`funz://` calculators. `fzi()`
  never scans them for variables. See `doc/core-functions.md` → "fzr" → `input_static`
  for the full write-up. A large (`FZ_STATIC_CANDIDATE_MIN_SIZE`, default 1 MiB)
  variable-free file left in `input_path` instead triggers a one-time warning
  suggesting `input_static`.
- `callbacks` is a **dict** (not a list) with any of: `on_start(total_cases,
  calculators)`, `on_case_start(case_index, total_cases, var_combo)`,
  `on_case_complete(case_index, total_cases, var_combo, status, result)`,
  `on_progress(completed, total, eta_seconds)`, `on_complete(total_cases,
  completed_cases, results_df)`. Unknown keys raise `ValueError`; callbacks run in worker
  threads and their exceptions are logged, not raised.
- `timeout` (seconds) overrides the model's `"timeout"` and `FZ_RUN_TIMEOUT`; `0` means
  no timeout, negative values raise `ValueError`.
- Ctrl+C interrupts gracefully; completed cases stay in `results_dir` and can be reused
  with `cache://_` when re-running into the same `results_dir` (fz renames the old one
  first, so `cache://<results_dir>` would not hit), or with `cache://<results_dir>`
  from a run into another directory.

### fz.fzd — adaptive design of experiments

```python
fz.fzd(input_path: str | None,
       input_variables: dict[str, str],     # "[min;max]" varied, "value" fixed
       model: str | dict | Callable,
       output_expression: str | None,       # e.g. "pressure" or "out1 + 2*out2"
       algorithm: str,                      # name or path to .py algorithm
       calculators: str | list[str] | int = None,
       algorithm_options: dict | str = None,  # dict, JSON string, or JSON file path
       analysis_dir: str = "analysis",        # CLI default: results_fzd
       input_static: list[str] = None) -> dict   # passed through to each iteration's fzr()
```

Returns `{"XY": DataFrame, "analysis": ..., "iterations": int,
"total_evaluations": int, "summary": str, "algorithm": str}`. Duplicate points within a batch are
deduplicated; previously evaluated points are cached across iterations and re-runs.
For file-based models, each iteration's cases live under
`<analysis_dir>/iter<NNN>/case_<i>/` — fzd always calls `fzr()` internally with
`case_naming="index"` (not overridable), since algorithm-generated design points
can carry many variables/long float values; `cache://` matching is by `.fz_hash`
content, not directory name, so this doesn't affect cross-iteration cache reuse.
`output_expression` (a str, or a list of str for multi-objective algorithms — one scalar per expression is passed to the algorithm) also reduces vector-valued outputs (lists, e.g. a time series)
to the scalar fzd needs: besides the usual math functions and indexing/slicing
(`series[-1]`), `sum()`, `len()`, `sorted()`, `mean()`, `median()`, `stdev()`,
`variance()` are available (e.g. `"mean(T_series)"`). Two different vector outputs
combine via `+` (concatenate then reduce, e.g. `"mean(a + b)"`) or `zip()`
(element-wise, e.g. `"sqrt(sum((x-y)**2 for x,y in zip(sim,ref))/len(sim))"` for an
RMSE). Referencing a vector output without reducing it raises a clear error and
that point is reported as failed, rather than crashing the run.

**Direct Python function model** (Python API only, no CLI equivalent): pass a
callable as `model` instead of a dict/alias. Then `input_path` must be `None`;
`input_variables` keys must match the function's parameters; `output_expression`
may be `None` (defaults to the first value of the function's return — scalar,
first list/tuple item, or first dict/namedtuple key); `calculators` must be an
`int` (default `1`): the number of points evaluated concurrently. `1` calls the
function sequentially in the calling thread (required for callables usable only
from that thread, e.g. an R function bridged in via reticulate); `N > 1` uses a
thread pool of N threads (thread-safe functions only), and any error raised then
aborts `fzd` with `fz.FunctionModelParallelError` instead of marking one point
failed. Each iteration's directory then contains
only a `values.csv` of that iteration's function inputs/outputs (no case dirs).

### fz.fzl — list and validate models/calculators

```python
fz.fzl(models: str = "*", calculators: str = "*", check: bool = False) -> dict
```

Returns `{"models": {name: {"path", "properties", "supported_calculators",
"check_status"...}}, "calculators": {alias_name: {"path", "uri", "supports_models",
"check_status"...}}}`. With `check=True`, each command of an alias's `models` map is
validated. Algorithms are not listed (`fz.list_installed_algorithms()`).

### Configuration, installer and discovery helpers

```python
fz.set_interpreter("R")        # formula interpreter: "python" (default) or "R"
fz.get_interpreter()           # -> "python" | "r"
fz.set_log_level("DEBUG")      # or a fz.logging.LogLevel; fz.get_log_level() reads it
fz.reload_config()             # re-read FZ_* env vars changed after `import fz`
fz.get_config()                # current Config object; fz.print_config() prints it

# Python twins of `fz install` / `fz uninstall` (global_install=True -> ~/.fz/)
fz.install_model(source, global_install=False)        # name, git URL or zip -> dict
fz.uninstall_model(model_name, global_uninstall=False)  # -> bool
fz.list_installed_models(global_list=False)           # -> {name: model dict}
fz.install_algorithm(source, global_install=False)
fz.uninstall_algorithm(algorithm_name, global_uninstall=False)
fz.list_installed_algorithms(global_list=False)
# short aliases: fz.install(model), fz.uninstall(model), fz.list_models()

fz.export(results_dir="results", export_dir="export", name="{case}_{file}",
          include=None, exclude=None, mode="copy", overwrite=False, dry_run=False)
# -> DataFrame (case, file, source, target, method, <variables>): copies every case's files
#    (mode="symlink": symbolic link, else hard link, else copy, per file; `method` says which)
#    into one directory; name placeholders {case} {index} {file} {name} {stem} {ext}
#    and the case variables ({x:.2f} works). Results dir untouched; collisions or
#    existing targets (without overwrite) raise before anything is written.

fz.discover_funz_servers(udp_port, listen_duration=10.0, stop_when=None)
# -> list of Funz calculators broadcasting on that UDP port (the funz:// port)
```

## CLI

Every Python function has a CLI twin: `fzi`, `fzc`, `fzo`, `fzr`, `fzl`, `fzd`
(also available as subcommands of `fz`: `fz input`, `fz compile`, `fz output`, `fz run`,
`fz design`, `fz list`). `fz install model|algorithm
<name|git-url>` installs aliases into `.fz/` (`--global` for `~/.fz/`): a bare name resolves
to `https://github.com/Funz/fz-<name>` (official wrappers, e.g. `fz-modelica`; browse
<https://github.com/orgs/Funz/repositories?q=fz->), and the install provides the model JSON
plus calculator script/alias. `fz uninstall model|algorithm <name>` removes them.
`fz export [results_dir] [export_dir]` (Python `fz.export`) copies each case's files into
one directory as `<case>_<file>` (flat layout; the results directory is not changed).

Flags per command:

```
fzi  [input_path]  --input_path/-i  --model/-m  --input_static  --format/-f
fzc  [input_path]  --input_path/-i  --model/-m  --input_variables/-v  --input_static  --output_dir/-o
fzo  [output_path] --output_path/-o --model/-m  --format/-f
fzr  [input_path]  --input_path/-i  --model/-m  --input_variables/-v  --results_dir/-r
     --calculators/-c  --format/-f  --case_naming {path,hash,index}  --input_static
fzl  --models/-m  --calculators/-c  --check  --format/-f
fzd  --input_dir/-i  --input_vars/-v  --model/-m  --output_expression/-e
     --algorithm/-a  --results_dir/-r  --calculators/-c  --options/-o  --input_static
fz export [results_dir] [export_dir]  --results_dir/-r  --export_dir/-o  --name/-n
     --include  --exclude  --symlink  --overwrite  --dry_run  --format/-f
```

`--input_static` (fzi/fzc/fzr/fzd): a static file path, or an inline JSON list of paths;
repeatable to add several. See `input_static` in `fz.fzr`'s signature above.

> **`fzd` flag divergence (easy to trip on):** `fzd`'s canonical input flags are
> `--input_dir`/`-i` and `--input_vars`/`-v` (fz ≥ 1.1 also accepts the `fzi`/`fzc`/`fzr`
> names `--input_path` and `--input_variables` as aliases; fz 1.0 took only the canonical
> names). It takes algorithm options via `--options`/`-o`, and has **no `--format`** — it
> prints a convergence summary and writes the design/analysis under `--results_dir`.
> `--input_dir` accepts a single file as well as a directory.

- Paths can be given positionally (`fzi input.txt -m mymodel`) or via flag
  (`fzi --input_path input.txt -m mymodel`), and these aliases work: `--variables` =
  `--input_variables`, `--calculator` = `--calculators` (repeatable), `--results` =
  `--results_dir`, `--output` = `--output_dir`. (fz 1.0 required the canonical flag names
  and had no positional form; the canonical flags work everywhere — prefer them.)
- `--format` accepts: `json`, `csv`, `html`, `markdown`, `table`. `fzl`/`fz list` only
  offer `json`, `markdown` and `table`; `fzc` and `fzd` have no `--format`.
- No CLI flag sets a timeout: use the model's `"timeout"` or `FZ_RUN_TIMEOUT`.
- `fzd --output_expression` takes one expression: the multi-objective list form is
  Python-only.
- `--input_variables` (fzc/fzr only) can be omitted when the input files declare no
  variables (a non-parametric dataset) — omitting it otherwise errors out listing the
  variable(s) found, so it's still required whenever the model actually has any.
- `--model` and `--input_variables` auto-detect their format: alias (bare name) → JSON
  file path (ends in `.json`) → inline JSON. `--calculators` takes a URI, JSON file path,
  a bare alias name, or an inline JSON list (`'["cache://run1", "sh://bash calc.sh"]'`);
  omit it entirely to auto-discover installed calculator aliases matching the model id
  (both `fzr` and `fzd` in fz ≥ 1.1). (fz 1.0: `--calculators` rejected bare alias names
  and `fzd` did not auto-discover — pass `fzd` calculators explicitly there.)
- Inline model definition (instead of, or overriding, `--model`): `--varprefix`,
  `--formulaprefix`, `--delim`, `--commentline`, `--interpreter`, and repeatable
  `--output-cmd NAME=COMMAND` for output parsers.
- `--input_vars` (fzd) takes JSON with `"[min;max]"` range strings for varied variables.
- `--input_variables` also accepts the short form `'a=1,b=[4,5,6]'` (fzd: `'x=[0;1],y=2'`).
  It is always a full factorial: a list of explicit cases (DataFrame) is Python-only.

Stream discipline: results go to stdout; logs (`FZ_LOG_LEVEL`), progress bar, and error
messages go to stderr (the progress bar is disabled when stderr is not a TTY). Exit codes:
non-zero on failure, and `fzr` exits 1 when no case reached status `done`. Use
`--format json` for machine-readable output.

## Model JSON schema

```json
{
    "id": "mymodel",
    "varprefix": "$",
    "formulaprefix": "@",
    "delim": "{}",
    "commentline": "#",
    "interpreter": "python",
    "timeout": 1800,
    "output": {
        "name": "shell command run in each case directory, stdout is the value"
    }
}
```

All fields optional except `output` (required to parse results). Defaults when absent:
`varprefix` `$`, `formulaprefix` `@`, `commentline` `#`, `interpreter` python; variables
accept both `$(x)` and `${x}`, formulas use `@{...}` (`delim` restricts both to one pair;
`var_delim` / `formula_delim` set them separately). Accepted key aliases:
`var_prefix`/`varchar`/`var_char` (= `varprefix`), `formula_prefix`/`formprefix`/
`form_prefix`/`formula_char`/`form_char` (= `formulaprefix`), `comment_line`/
`comment_char`/`commentchar`/`comment` (= `commentline`). `id` links the model to
calculator alias files. Search path for aliases: `./.fz/models/<alias>.json` then
`~/.fz/models/<alias>.json`. `timeout` (int seconds, or `null`/`0` to disable) overrides
`FZ_RUN_TIMEOUT` for this model; an explicit `timeout=` argument to `fzr()` still
wins over both.

Static files identical across every case (never templated) are declared via `fzr`'s
`input_static` argument, not the model — see `fz.fzr` above and `doc/core-functions.md`
→ "fzr" → `input_static`.

## Calculator JSON schema

```json
{
    "uri": "ssh://user@cluster.edu",
    "models": {
        "mymodel": "bash /absolute/path/run_mymodel.sh"
    },
    "code_id": "mymodel@v1",
    "version_cmd": "bash /absolute/path/run_mymodel.sh --version"
}
```

`models` maps model `id` → command on that machine (the compiled input file names are
appended to the end of the command). Search path: `./.fz/calculators/<alias>.json` then `~/.fz/calculators/`.
`code_id` (optional) names the calculator's code installation, not its command/host - two
calculators sharing the same `code_id` share `cache://` results even with different
commands; different `code_id`s never match. `version_cmd` resolves `code_id` by running a
command on the calculator instead (once per calculator per process, when a campaign resolves
its calculators); a `version_cmd` that exits non-zero leaves the calculator with no `code_id`
(warning) rather than using its error message. `version_cmd` is executed code (locally for
`sh://`, remotely for `ssh://`). See
`doc/parallel-and-caching.md` → "Cache identity across calculators".

## Calculator URI grammar

```
sh://command                                  local shell (default when omitted)
ssh://user@host[:port]/command               remote SSH (paramiko, SFTP transfer, key auth)
slurm://[user@host[:port]]:partition/command  SLURM srun; local form slurm://:partition/cmd
                                              (both SLURM forms accept ?cores=&mem=&time=&nodes=
                                               &ntasks=&gres=&account=&qos=)
slurm-array://:partition/command[?cores=N&maxrunning=M]  local SLURM: all cases batched in one sbatch job array
cache://path                                  reuse prior results by input-file hash
funz://[host]:port/ModelName                  legacy Java Funz server protocol
```

## Per-case execution lifecycle

For each case, fz: compiles inputs into `results_dir/<case>/`; copies them to a temp dir
on the calculator (under `.fz/tmp/`); runs the command with the input file names appended
at the end of the command line; captures `out.txt` (stdout), `err.txt` (stderr), `log.txt`
(command, host, env, timings, exit status), plus `info.txt`, `history.txt`, `.fz_hash`;
copies everything back; runs the `output` parsing commands; sets `status`. Failed cases
are retried, on another calculator when there is one, up to `FZ_MAX_RETRIES` attempts
(default 5).

Constraints worth knowing (full list: `doc/limitations.md` in the fz repo):

- **Reserved file names**: fz rewrites `log.txt`, `info.txt`, `history.txt` and
  `.fz_hash`; `out.txt`/`err.txt` receive the captured stdout/stderr, so a code file
  with one of these names holds whichever was written last. Results root: `manifest.json`,
  `ro-crate-metadata.json`, `cases.csv`.
- **`sh://` command line**: the compiled input names are appended to the end of the whole
  command (after pipes/redirections); a bare file name is made absolute in the launch
  directory only if it exists there and not in the case directory. Put file handling in a
  script run as `sh://bash run.sh`.
- **Parallelism** = number of non-cache calculator entries; `FZ_MAX_WORKERS` only caps it.
- **Config is read at import**: after changing `os.environ["FZ_..."]`, call
  `fz.reload_config()`.
- **Cache key** = SHA-256 of input files (+ `code_id` when declared), never the command.

## Environment variables

```
FZ_LOG_LEVEL                 QUIET | ERROR (default) | WARNING | INFO | DEBUG
FZ_MAX_WORKERS               cap on parallel cases (never above the number of calculator entries,
                              except slurm-array://)
FZ_MAX_RETRIES               attempts for failed cases (default 5)
FZ_RUN_TIMEOUT                per-calculation timeout in seconds (default 3600 = 1h for sh://,
                              funz://; unlimited for ssh://, slurm:// when unset);
                              a model's own "timeout" entry overrides this; 0 = no timeout
FZ_SLURM_POLL_INTERVAL       seconds between sacct/squeue polls for slurm-array:// (default 2)
FZ_SLURM_ARRAY_WINDOW        seconds slurm-array:// gathers cases before one sbatch (default 1)
FZ_RO_CRATE                  0 to disable the ro-crate-metadata.json written (default 1) next to
                              each campaign's manifest.json (fzr and fzd always write manifest.json)
FZ_SSH_AUTO_ACCEPT_HOSTKEYS  1 to skip the interactive host-key prompt shown with password auth
                              (key auth already auto-adds unknown hosts)
FZ_SSH_KEEPALIVE             SSH keepalive interval in seconds (default 300)
FZ_INTERPRETER               default formula interpreter: python (default) | R
FZ_SHELL_PATH                bash location on Windows (MSYS2/Git Bash bin dirs)
FZ_CASE_NAMING                fzr case dir naming: path (default) | hash | index
FZ_STATIC_CANDIDATE_MIN_SIZE  bytes threshold for the input_static warning (default 1048576; 0 disables)
FZ_CACHE_STRICT               1 to refuse a cache:// match whose code_id can't be verified (default 0: warn+accept)
FZ_CACHE_ACCEPT_LEGACY        1 to let cache:// consider pre-v2 (MD5, no code_id) cache dirs (default 0: ignored,
                              with a one-time warning per campaign)
FZ_MCP_ROOT                   fz-mcp workspace root for file paths (default: cwd)
FZ_MCP_TRUSTED                0 restricts fz-mcp to installed aliases and confined paths (default 1)
FZ_MCP_TRANSPORT              fz-mcp transport: stdio (default) | sse | streamable-http
FZ_MCP_ALLOW_NETWORK_TRANSPORT  1 to allow a non-stdio FZ_MCP_TRANSPORT (default 0: refused)
```

## Variable syntax in input files

```
$name             variable
${name}           variable, explicit delimiters
${name~default}   variable with default value
@{expr}           formula, evaluated at compile time (may reference $vars)
#@ code           interpreter context line (imports, constants, function defs)
$(name)           variable with the Java-Funz "()" delimiters. A model with no "delim"/
                  "var_delim" key reads both $(name) and ${name} (fz >= 2.0; fz 1.2 read
                  only $(name) in Python, only ${name} on the CLI): set "delim" when the
                  template contains other ${...} text, e.g. shell snippets
```

## MCP server

`fz-mcp` (the `mcp` extra of `funz-fz`) serves `fzi`, `fzc`, `fzr`, `fzo`, `fzl` over
MCP `stdio` only (network transport refused unless `FZ_MCP_TRANSPORT` + `FZ_MCP_ALLOW_NETWORK_TRANSPORT=1`
are both set). `fzc`/`fzr` are tagged `destructiveHint`/`openWorldHint`, `fzi`/`fzo`/`fzl` are
`readOnlyHint` (advisory - a client ignoring them can still trigger code execution via prompt
injection in trusted mode). Paths always confined to `FZ_MCP_ROOT`; trusted by default (equivalent
to shell access - see doc/mcp-server.md), `FZ_MCP_TRUSTED=0` restricts models/calculators to
installed aliases only, independent of fz core (which has no `trusted` parameter and will not gain one).
