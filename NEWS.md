# FZ Release Notes

## Unreleased

- New `fz export` command (Python: `fz.export()`): copies the files of every case of a
  results directory into one directory, named `<case>_<file>` by default
  (`x=1,y=2_output.txt`). `--name` sets the name from a template (`{case}`, `{index}`,
  `{file}`, `{name}`, `{stem}`, `{ext}` and the case variables, e.g. `'{x}_{y}_{name}'`);
  `--include`/`--exclude` filter files, `--symlink` links instead of copying (symbolic
  links when possible, else hard links, else copies, with a warning),
  `--dry_run` prints the mapping. The results directory is left unchanged. See
  `doc/exporting-results.md` (#118).
- Prototype OpenTURNS coupling (`examples/openturns/`, not part of the API): an fz model
  becomes an `ot.Function`, each OpenTURNS sample one `fzr` run. See `doc/openturns.md`.
- Agent skill: the `ssh://` syntax is shown as `ssh://user@host[:port]/command` (key auth);
  a password in the URI still works but fz warns against it.
- Claude Code plugin moved to `plugins/fz/` (skill now in `plugins/fz/skills/fz/`, slash
  commands in `plugins/fz/commands/`) so it can be submitted to the Claude plugin
  directory, which only accepts a folder of Markdown/JSON/images. The marketplace
  (`/plugin install fz@funz`) points to it; reinstall the plugin to pick up the new path.
  Adds a listing icon (the Funz logo) and a `displayName` ("Funz fz"). Copy the skill
  from `plugins/fz/skills/fz/` instead of `skills/fz/`. `skills/fz` remains as a symbolic
  link to it, so old links keep working; copy through it with `cp -rL skills/fz ...`
  (a plain `cp -r skills/fz` copies the link itself, which then points nowhere).

## Version 2.0 (2026-11-08)

**This release contains behavior changes that are not backward compatible, hence the
major version** (Python 3.8 dropped, cache key, default delimiters, timeouts, `sh://`
path resolution, `fz list` JSON). Read the summary below before upgrading. It also fixes wrong results with some
`sh://` commands and a command-injection issue present in 1.2: upgrading is recommended.

### Upgrading from 1.2: behavior changes at a glance

Each item is detailed in its section below.

- Python 3.8 is no longer supported (`requires-python >= 3.9`).
- `"path"` case directory names percent-encode unsafe characters (`a/b` -> `a%2Fb`).
- `cache://` uses a SHA-256 `.fz_hash` ("v2"); caches written by fz <= 1.2 are ignored
  unless `FZ_CACHE_ACCEPT_LEGACY=1`.
- `ssh://` and `slurm://` have no default timeout (was 3600 s); `timeout=0` and
  `FZ_RUN_TIMEOUT=0` now mean "no timeout" (they timed every case out immediately).
- A model without `delim` reads both `$(x)` and `${x}` as variables (Python read only
  `$(x)`, the CLI only `${x}`).
- `fzr()` raises `ValueError` when `results_dir` looks like a calculator URI.
- `sh://` resolves a word to the launch directory only if the file exists there and not
  in the case directory (results of commands such as `cat in.txt > out.txt` obtained
  with 1.2 should be re-checked).
- `fz list --format json`: calculators are keyed by alias name (with `path`, `uri`).
- `fz-mcp`: `FZ_MCP_TRUSTED=0` restricts at the MCP layer; network transports need
  `FZ_MCP_ALLOW_NETWORK_TRANSPORT=1`.
- Code that patched `fz.runners.run_command` must patch `fz.runners.sh.run_command`.

### Usability fixes found while reviewing the documentation

- **`0` means "no timeout" everywhere**: `timeout=0` and `FZ_RUN_TIMEOUT=0` made every
  case time out immediately; they now disable the timeout, like a model `"timeout": 0`.
  A negative `timeout=` raises `ValueError`.
- **Default variable delimiters**: a model without `delim`/`var_delim` now recognizes
  both `$(x)` and `${x}` (it only recognized `$(x)`, so `${x}` was silently left in the
  compiled files), and the CLI without `--model` uses the same default (it used `{}`
  only). A model with an explicit `delim` is unchanged. Templates containing other
  `${...}` text (e.g. shell snippets) with a model that sets no `delim` now report those
  names as variables: set `delim` in such models. To make this visible, `fzi()` (and so
  `fzc()`/`fzr()`) logs a warning, once per input and set of names, when `${...}` names
  appear next to `$(...)` variables in a model without `delim`, and the
  `input_variables is required` error names the `${...}`-only variables. Results are
  unchanged; a template using only `${x}` does not warn (issue #101).
- **`fzr()` rejects a `results_dir` that looks like a calculator URI** (`ValueError`):
  `fzr(path, vars, model, "sh://bash run.sh")` used to create a directory named after the
  URI and run every case without calculator.
- **`fz list` / `fzl`**: calculator aliases are listed by file name with their `uri`
  and `path`; `--check` validates the command of each entry of an alias's `models` map,
  so installed-wrapper aliases (`{"uri": "sh://", "models": {...}}`) no longer fail with
  `Empty sh:// command`. A project alias shadows a global one with the same name.
  The `fzl` and `fz list` output code is shared.
- **Global installs**: `.fz/...` paths in a calculator alias are resolved against the
  `.fz/` directory the alias was loaded from, so `fz install model <X> --global` wrappers
  (`bash .fz/calculators/<X>.sh`) run from any directory.
- **`.fz/tmp/`**: empty `fz_temp_*` directories are removed after each run (files left
  behind are still kept for inspection).
- New `tests/test_usability_fixes.py` (also covers the exception handling below).

### Documentation: constraints page, corrected examples, skill review

- New `doc/limitations.md`: constraints and pitfalls checked by running fz (argument
  order, parallelism, timeouts, `sh://` argument appending, reserved file names, cache
  key, CLI/Python differences, SSH, `fz list`, `--global` installs, security).
- Fixed ~130 `fz.fzr(...)` examples in `doc/` and `examples/` that passed the calculator
  as the 4th positional argument (that slot is `results_dir`: a directory named after the
  URI was created and every case failed); they now use `calculators=`/`results_dir=`.
- Examples changing `os.environ["FZ_..."]` after `import fz` now call
  `fz.reload_config()` / `fz.set_log_level()`; `fz.shell_path` imports replaced by
  `fz.shell`; nonexistent `funz://...?timeout=` removed.
- Behaviors now documented as they are:
  - `?var` is not converted to `$var` (needs `"varprefix": "?"`); notebook 02 fixed;
  - `fzc` writes one sub-directory per case even for scalar values; `fzo` must target
    case directories (the skill's verification ladder used `compiled/input.txt`);
  - first Ctrl+C terminates running cases and `fzr` returns (it does not wait for them);
  - `cache://_` resumes into the same `results_dir`;
  - no interactive SSH password prompt; `funz://` port is the UDP discovery port;
  - `fzd` has no `--format`; `fz list` does not list algorithms; DataFrame designs are
    Python-only.
- Agent skill and `/fz:run`: status values, `FZ_MAX_WORKERS` only caps, function-model
  `fzd` concurrency, `slurm-array://`, reserved file names, timeouts.

### Fix: potentially wrong results with `sh://` commands (P0-8)

- Path resolution in `sh://` commands converted every word that looked like a
  file name to an absolute path in the launch directory without checking that
  it exists. With `sh://cat in.txt > out.txt`, the calculation read the
  **un-substituted** template from the launch directory instead of the case's
  compiled file, and wrote `out.txt` outside the case directory (shared across
  parallel cases), with no error. A word is now resolved only if it exists in
  the launch directory and does not exist in the case directory; targets of
  `>`/`>>` redirections are never resolved (stricter than "unless existing":
  writing into the launch directory is the defect). Each resolved word is
  logged at info level. Scripts located only in the launch directory
  (`sh://bash script.sh`) still resolve. Results obtained earlier with
  commands referencing input or output files by bare name should be re-checked.

### Cache identity follow-ups (P0-1)

- `cache://` now logs a one-time warning per campaign when it ignores a legacy
  (v1, MD5) cache entry, naming `FZ_CACHE_ACCEPT_LEGACY=1` (previously skipped silently).
- README "Threat Model" now lists `version_cmd` as executed code (locally for
  `sh://`, on the remote host for `ssh://`).
- A `version_cmd` that exits with a non-zero status (e.g. docker daemon down)
  no longer yields its error message as `code_id`; the calculator is treated
  as having no declared identity, with a warning.
- `version_cmd` was executed with the value of `FZ_SHELL_PATH` as the shell
  program (it is a list of directories, not an executable), so it always failed
  when `FZ_SHELL_PATH` was set (e.g. Windows/MSYS2); it now goes through fz's
  regular shell handling.
- `examples/Telemac` calculator alias declares a `version_cmd` (docker image id),
  since the image tag `latest` moves.

### Documentation (P1-5)

- `README.md` reduced from ~3 450 to ~290 lines: an entry point with features,
  installation, quick start, the six functions, key concepts, configuration
  essentials, the Threat Model, AI-agent/MCP pointers and links.
- All the documentation is now in `doc/`, one file per topic, **deduplicated**. The former
  README sections were merged into the page that already covered the same topic
  (`core-functions.md`, `model-definition.md`, `calculators.md`, `parallel-and-caching.md`,
  `quick-examples.md`, `installing-models.md`, `overview.md`, `interrupt-handling.md`,
  `configuration.md`): only what the page lacked was added; duplicates were dropped. Topics
  without an existing page became new files (`cli-usage.md`, `configuration.md`,
  `custom-algorithms.md`, `installation.md`, `quick-start.md`, `interrupt-handling.md`,
  `breaking-changes.md`, `troubleshooting.md`, `development.md`, `ai-agents.md`,
  `resources.md`); see `doc/INDEX.md`.
- The two `fzd` sections of `cli-usage.md` were merged, the CLI snippets of `core-functions.md` replaced
  by links to it, and every ```python block of `README.md` and `doc/` is now valid Python
  (protocol transcripts are ```text; `tests/test_docs_python_blocks.py` guards it).
- Documentation errors found and fixed while merging: `fzr(callbacks=...)` takes a dict of
  named callbacks (`on_start`, `on_case_start`, `on_case_complete`, `on_progress`,
  `on_complete`), not a list of functions; there is no `fz list algorithms/models` CLI
  command nor `fz.list_algorithms()` (use `fz list` and `fz.list_installed_algorithms()`);
  an alias without an entry for the requested model does not raise a "does not support
  model" error (the bare URI is used); the `.fz_hash` example now shows the v2 format.
- Old links `README.md#<section>` still land on a "Former README sections" list that
  points to the new pages. `tests/test_readme_structure.py` and
  `tests/test_docs_consistency.py` guard the README size, the links, the legacy anchors and
  that every `FZ_*` variable cited exists in the code. The `sh://` file-resolution rule
  (P0-8) is now documented in `doc/calculators.md`.

### Timeout warning (P0-4 follow-up)

- The "No timeout set for ssh:// / slurm:// calculations (unlimited)" warning is
  now logged once per scheme and `fzr()` campaign instead of once per case.

### Remote interrupt command quoting (P0-3 follow-up)

- On interrupt, the best-effort remote `pkill -P $(pgrep -f '<pattern>')` for
  `ssh://` (command prefix) and `slurm://` (partition from the URI) interpolated
  its pattern inside single quotes without quoting: a `'` in the URI partition
  or command allowed remote shell injection on that path. The pattern is now
  passed through `shlex.quote` (`fz.runners.ssh.build_kill_cmd`). The
  `version_cmd` warning also no longer prints a password embedded in the URI.

### Claude Code plugin and Agent Skill

- `skills/fz/` (shipped by the `fz` Claude Code plugin) follows the changes above:
  `slurm-array://`, `manifest.json`/RO-Crate, `fz-mcp` and its variables, cache
  identity (`code_id`, `version_cmd`, `FZ_CACHE_STRICT`, `FZ_CACHE_ACCEPT_LEGACY`),
  the threat model, `sh://` path resolution (P0-8), `version_cmd` failures, and the
  documentation review (keyword arguments for `fzr`, `fzc` sub-directories, status
  values, timeouts, default delimiters, `cache://_`, reserved file names).
- `/fz:run` reports all status values and warns about `fzr`'s argument order.
- The plugin manifests (`.claude-plugin/plugin.json`, `marketplace.json`) are bumped to
  `2.0.0`, aligned with the package release.
- Skill audit against the code and by running fz: the `fzd` example passed
  `max_iterations` to `bfgs.py`, which reads only `max_iter` (the option was silently
  ignored and 100 iterations ran); a failed runner gives status `failed`, not `error`;
  reserved names are described as they behave (`out.txt`/`err.txt` are shared with the
  captured streams, last writer wins); retries use the same calculator when it is the
  only one; `cache://_` to resume into the same `results_dir`; `#title`/`#author` are
  not displayed by fz; official repository names keep the code's case (`fz-Modelica`).
  Added: `nsga2.py` and `montecarlo_uniform.R`, the `fz-Model`/`fz-Algorithm`/
  `fz-AlgorithmR` templates, `fzo`'s `_output_error` column, `fzd`'s `algorithm` key,
  `grep(group=, cast=)`, the `FZ_SSH_KEEPALIVE` default. Two new
  `tests/test_skill_static.py` checks: every example algorithm is mentioned, and the
  `algorithm_options` keys of the skill's examples exist in the algorithm's `#options`.

### Project metadata (P1-5)

- Added `CITATION.cff` (author and repository metadata only; no version, DOI
  or ORCID declared yet). `tests/test_project_metadata.py` checks that it parses.
- Python 3.14 is promoted from an Ubuntu-only `3.14-dev` job to CI's stable
  matrix (Linux, macOS, Windows) and declared via a classifier (P0-5). The
  project's guard `tests/test_python_version_support.py` requires the two to
  match. Dependency wheel availability on 3.14 is verified by that CI run only.

### Release tooling: one version source

- `manifest.json` (`fz_version`, and the RO-Crate `fz` entity) and `fz.config`'s
  summary reported `1.0`: they read the never-updated `fz/_version.py`. They now read
  `fz.__version__` (`fz/__init__.py`), the same source as `pyproject.toml` and
  `fz --version`. `tests/test_manifest.py` checks it.
- `release.yml` now runs `scripts/stamp_version.py` before building, so released
  packages carry the commit date and hash of the released commit.
- `release.yml` builds the pure-Python wheel and the sdist once (it built 16 identical
  wheels on an OS x Python matrix that excluded 3.14 on Windows/macOS), checks them
  (`twine check`, single `py3-none-any` wheel, release tag equal to `fz.__version__`),
  then installs that wheel on the same OS x Python matrix as `ci.yml` and runs a smoke
  test (`fz --version`, `fzi`/`fzc`, and `fzr` with `sh://` except on Windows) before
  anything is published (issue #102).
- `ci.yml` likewise replaces its 3 identical per-OS wheel builds and separate sdist job
  with one `build` job, which also installs the wheel in a fresh venv outside the
  checkout, so packaging errors (a module or package data missing from the wheel) are
  caught on every pull request instead of at release time. Both workflows share
  `scripts/check_dist.py` (`tests/test_check_dist.py`).

### Breaking changes

- **Dropped Python 3.8 support** (P0-5). `requires-python` is now `>=3.9` and
  classifiers cover 3.9-3.14 (matching what CI tests: Linux, macOS and Windows,
  except Python 3.9 on Windows). Python 3.8 reached end-of-life in October 2024
  and was not exercised by CI; the code likely still runs there, but it is no
  longer a declared or tested target. (3.14 was first exercised as an
  Ubuntu-only `3.14-dev` job, then promoted: see "Project metadata".)

### Case-name/remote-command injection and credential leakage fixed (P0-3)

- **Breaking change**: `"path"`-scheme case directory names (the default) now
  percent-encode `/ \ : * ? " < > | %` and control characters in each
  variable's key/value, and a value that would otherwise encode to exactly
  `.` or `..`. A case directory name for a value like `../../evil` or
  `a/b` therefore looks different than before (e.g. `x=..%2F..%2Fevil`
  instead of creating `x=..` and `evil` as separate directories - which
  could previously land outside the results directory). The original,
  un-encoded values are unaffected in `info.txt` and `cases.csv`, and `fzo()`
  decodes directory names back when it rebuilds variable columns from them
  (`x=a%2Fb` -> `x = "a/b"`). As an
  additional guard, fz now refuses to create a case's result/temp directory
  at all if it would resolve outside the results/temp directory.
- `ssh://`/`slurm://` remote execution: `mkdir`, `cd`, `rm -rf`, and every
  input file name passed to the remote shell are now `shlex.quote()`-d, and
  a remote cleanup (`rm -rf`) is refused (logged as an error instead) unless
  the target path is under fz's own `.fz/tmp/fz_calc_*` (or `fz_slurm_*`)
  prefix. This does not affect the calculator/model's own command line
  (`sh://`/`ssh://`/`slurm://` command text), which is intentionally left
  as-is (see P0-2's documented threat model).
- The remote `log.txt`/`out.txt`/`err.txt` write no longer uses a
  `cat > file << 'EOF' ... EOF` heredoc on the remote shell: a calculation's
  own stdout/stderr containing a line that is exactly `EOF` could close the
  heredoc early and have the rest of the output executed as remote shell
  commands. These files are now written directly from the already-fetched
  local `stdout`/`stderr` data, with the timestamp computed in Python
  instead of a remote `$(date)`.
- A password embedded in an `ssh://user:pw@host` (or `slurm://user:pw@host`)
  calculator URI is no longer written in plaintext to the results
  DataFrame's `calculator`/`command` columns, `history.txt`, `info.txt`, or
  the console/debug logs - `redact_uri()` (moved to the new `fz/uri.py`,
  still re-exported from `fz/manifest.py`) is applied at every point a
  calculator URI is persisted or printed. The full URI is still used, only
  in memory, to actually open the connection. The "password provided in
  URI" security warning is now emitted once per host per process instead of
  once per connection attempt.

### Robustness: an unexpected exception in one case no longer aborts the campaign

- When fewer than two workers run (a single case or a single calculator),
  `fzr()` ran cases without catching unexpected exceptions from fz itself: one
  such error aborted the whole campaign. Each case is now isolated, as in the
  parallel path: the case gets `status="error"` and the others continue.
- In both paths the message of such an exception now reaches the `error` column
  (`Unexpected error: ...`); it was stored under an `error_message` key that the
  results table did not read, leaving `error` empty.
- The once-per-host de-duplication of SSH/SLURM security warnings (P0-3 below) is keyed
  by host *and* message, so a second distinct warning for the same host (e.g. "no
  username provided" after "password in URI") is still shown.
- `fzd` with a file-based model left an empty `iterNNN_<timestamp>/` directory next to
  each `iterNNN/` of its `analysis_dir`: it created `iterNNN/` before calling `fzr()`,
  which renames an existing `results_dir`. Results and cross-run cache reuse were not
  affected (Funz/fz#106).
- A failed `#require:` auto-install of an algorithm reported an empty `Error:`: pip's
  stderr was piped but never read. The message now ends with pip's output (stderr, else
  stdout), or states its exit status when pip printed nothing (Funz/fz#110).

### `cache://` key: SHA-256, versioned `.fz_hash`, calculator `code_id` (P0-1)

- `.fz_hash` is now a versioned ("v2") SHA-256 format with an optional
  `# code_id: ...` header line, instead of a bare list of MD5 lines.
- The cache key never included the calculator's command or a model hash, and
  still doesn't: the exact same code is routinely invoked differently per
  calculator (`bash run.sh` locally vs. `/opt/telemac/v8p5/run.sh` over SSH),
  and keying on the command would defeat cache sharing across calculators.
  Instead, a calculator alias may declare an optional `code_id` (its code
  installation's identity, e.g. `"telemac@v8p5"`) or a `version_cmd` that
  resolves it by running a command on the calculator (once per calculator per
  session). Two calculators sharing the same `code_id` share `cache://`
  results regardless of command; different `code_id`s never match.
- With no `code_id` declared on either side, a match is still accepted
  (backward compatible) with a one-time warning per campaign;
  `FZ_CACHE_STRICT=1` refuses such unverifiable matches instead.
- **Breaking change**: a pre-v2 (MD5, no header) cache directory written by
  an older `fz` is now ignored by `cache://` by default (it has no `code_id`
  at all). Set `FZ_CACHE_ACCEPT_LEGACY=1` to consider it - still subject to
  the same "unknown identity" warning/`FZ_CACHE_STRICT` rule.
- `manifest.json` (P1-4) records each case's `code_id` when known.
- See `doc/parallel-and-caching.md` → "Cache identity across calculators" and
  `doc/calculators.md` → "Cache Identity (`code_id`)".

### MCP server: tool annotations, stdio-only transport, decoupled restricted mode (P0-7)

- `fzc`/`fzr` are registered with `destructiveHint`/`openWorldHint`; `fzi`/`fzo`/`fzl`
  with `readOnlyHint`. These are advisory MCP hints for well-behaved clients, not a
  security boundary - see `fz-mcp`'s module docstring and `doc/mcp-server.md`.
- `fz-mcp` only starts a network transport (`sse`/`streamable-http`) when both
  `FZ_MCP_TRANSPORT` and `FZ_MCP_ALLOW_NETWORK_TRANSPORT=1` are set explicitly (a
  warning is logged); it refuses to start otherwise, rather than silently using
  `stdio`. New env vars: `FZ_MCP_TRANSPORT`, `FZ_MCP_ALLOW_NETWORK_TRANSPORT`.
- **Breaking change**: `FZ_MCP_TRUSTED=0` (restricted mode) no longer depends on,
  or tries to pass, an fz core `trusted` parameter - fz core does not have one and
  will not gain one (see P0-2 below). Previously this made restricted mode always
  refuse to start (`_core_supports_trusted()` was always `False`); it now actually
  works, restricting models/calculators to installed aliases at the MCP layer only.

### Threat model documented; formula/template isolation not pursued (P0-2)

- New "Threat Model" section in `README.md`: templates, `#@` preprocessing lines,
  `@{...}` formulas, and output-parsing/calculator commands all run as code with
  the user's privileges - don't run a model/algorithm/calculator alias from a
  source you don't trust.
- `fz install <url>` (and `fz install algorithm <url>`) now print a one-time
  reminder of this when installing from a network source.
- No code changes to `fz/interpreter.py`/`fz/outparsers.py`/`fz/algorithms.py`: a
  restricted-language mode (AST whitelist) was evaluated and not pursued, since it
  would break real usage in this repository (`#@import math`, multi-line
  formulas, R formula contexts, `python -c` output parsers). Isolation is
  deferred until there's a concrete need for it (network-facing exposure,
  running third-party models), not built speculatively.

### SLURM: new `slurm-array://` calculator (sbatch job arrays)

- `slurm-array://:partition/script` submits all cases as ONE `sbatch --array` job
  (cases arriving within `FZ_SLURM_ARRAY_WINDOW`, default 1 s, are batched; a single
  calculator URI runs N cases concurrently). One shared monitor thread follows every
  task via `sacct` (`squeue` fallback; `FZ_SLURM_POLL_INTERVAL`, default 2 s) instead of
  one blocked thread per case. Local SLURM only. `slurm://` is unchanged (blocking `srun`).
- Resources in the URI for both protocols: `?cores=4&mem=8G&time=01:00:00` (`cores`,
  `mem`, `time`, `nodes`, `ntasks`, `gres`, `account`, `qos`); `maxrunning=M` throttles an
  array (`--array=0-N%M`). Validated against a whitelist.
- Verified on a real SLURM (podman container) and with mocked commands
  (`tests/test_slurm_async.py`). PSI/J decision: see `doc/slurm-architecture.md`.

### Cleanup: README consistency and test suite

- README: removed references to nonexistent files (`tests/test_parallel.py`,
  `setup.py`, `docs/`, `fz.github.io`, `examples/variable_substitution.md`,
  `examples/algorithms/PLUGIN_SYSTEM.md`); `paramiko` and `pandas` are documented as
  the required dependencies they are in `pyproject.toml`.
- New `tests/test_readme_paths.py` fails if README.md cites a nonexistent repo path.
- Removed residual debug scripts under `tests/` (`debug_simple_test.py`,
  `test_debug_*.py`); `test_current_dir_fix.py` is kept.

### Breaking change: `ssh://` and `slurm://` have no default timeout

- The built-in 3600 s run timeout no longer applies to `ssh://` and `slurm://`
  calculators (jobs may wait in a queue for longer than an hour). `sh://` and
  `funz://` keep 3600 s.
- Setting `FZ_RUN_TIMEOUT` explicitly still applies to every calculator type, as do
  the model's `timeout` entry and the `timeout=` argument.
- A warning is logged at launch when an `ssh://`/`slurm://` calculation runs without
  a timeout.

### `fz/runners.py` split into a `fz.runners` package (no behavior change)

- One module per backend (`sh`, `ssh`, `slurm`, `funz`, `cache`) plus `errors`,
  `manager`, `resolve`, `dispatch`; no module exceeds 1 000 lines.
- New abstract `fz.runners.base.Calculator` interface (`run`, `submit`, `poll`,
  `fetch`, `cancel`); backends implement the blocking `run`, and the default
  `submit`/`poll`/`fetch`/`cancel` run it on a worker thread.
- All historical `from fz.runners import ...` names are still exported. Code that
  patched `fz.runners.run_command` must now patch `fz.runners.sh.run_command`.

### Campaign manifest and RO-Crate

- `fzr()` now writes `manifest.json` in the results directory: fz/Python/platform
  versions, UTC start/end times, model (+ SHA-256), calculators (URI credentials masked),
  hosts, and per-case status, inputs and `.fz_hash` SHA-256.
- `fzd()` writes a campaign-level `manifest.json` in the analysis directory (algorithm
  and options, variables, iterations, links to the per-iteration manifests).
- An RO-Crate 1.1 `ro-crate-metadata.json` is written next to each manifest by default;
  set `FZ_RO_CRATE=0` to disable. New files only; no existing behavior changes. Write
  failures log a warning and never fail the run.

### MCP server for AI agents (`fz-mcp`)

- New optional entry point `fz-mcp` (`pip install 'funz-fz[mcp]'`) exposing `fzi`, `fzc`,
  `fzr`, `fzo`, `fzl` as MCP tools (`fzd` is not exposed). Trusted by default (no
  isolation of templates/formulas); `FZ_MCP_TRUSTED=0` restricts models/calculators to
  installed aliases (as revised by P0-7 above: the initial version of this mode required
  an fz core `trusted` parameter and therefore never started). Paths are always confined
  to `FZ_MCP_ROOT`. Requires Python >= 3.10.

### Error reports no longer blame the command for a code's "not found" message

- Any stderr containing "not found" or "No such file or directory" was reported as
  `Command not found locally: 'bash'` (or `... on remote server` for ssh/slurm),
  even when the command ran and the simulation code itself printed e.g.
  "library not found" and exited with its own status. Such cases now fall back to
  the generic report (`Command failed with exit code N. stderr: ...`) or to
  "Input file not found".
- A missing command is recognized from the shell's own messages
  (`bash: foo: command not found`, `sh: 1: foo: not found`, Windows
  "is not recognized as ..."), or from a bare "not found" / "No such file or
  directory" with exit code 127. The report names the missing command taken from
  the shell message (e.g. `'cas5'` inside a runner script), not the launcher `bash`.
- Windows (local runs): "'x' is not recognized as an internal or external command"
  still reports `x` as missing; "The system cannot find the path specified" does
  only with a missing-command exit code (3, 9009 or 127), since programs print it
  for missing data paths too; "The system cannot find the file specified" is
  reported as an input file not found.

### `fz install model` installs every model of a repository

- A wrapper repository shipping several `.fz/models/*.json` (e.g. fz-Scale's
  `Scale-keno`/`Scale-shift`/..., or a code and its coupling chain) now gets all of
  them installed. Previously only the first file found was installed, in
  filesystem order, so the installed model was arbitrary. `install_model()` also
  returns `model_names` and `install_paths`; `model_name`/`install_path` still
  refer to the first model (sorted by file name).

### `fzc`/`fzr` now pre-evaluate formulas from inline variable defaults

- When an input file declares a variable default (`$(x~3)`) and a formula that
  uses it (`@{x * 2}`), `fzc`/`fzr` now substitute the default and evaluate the
  formula (`x = 3`, `y = 6`), matching what `fzi` already reported. Previously
  the variable was substituted but the formula was left uncompiled. Explicitly
  passed `input_variables` still override the inline defaults.

## Version 1.2 (2026-09-04)

### Claude Code plugin: slash commands added

- The `fz` Claude Code plugin (install with `/plugin marketplace add Funz/fz`
  then `/plugin install fz@funz`) now ships four slash commands alongside the
  Agent Skill: `/fz:wrap` (wrap a simulation code and verify it step by step),
  `/fz:run` (run a parametric study), `/fz:design` (adaptive design of
  experiments / optimization / calibration with `fzd`) and `/fz:install`
  (find and install an official `fz-<code>` wrapper or algorithm). Plugin
  bumped to 1.2.0, aligned with the package release.

### Default run timeout raised to 1h, per-model override

- `FZ_RUN_TIMEOUT`'s default changed from 600 seconds (10 minutes) to 3600
  seconds (1 hour).
- Models can now set their own `"timeout"` entry (int seconds) to override
  `FZ_RUN_TIMEOUT` for that model specifically. Setting it to `None`/`null`
  or `0` disables the timeout entirely for that model. An explicit
  `timeout=` argument to `fzr()`/`fzc()` still takes precedence over both.

### `--input_variables` no longer required for variable-free datasets

- `fzc`/`fzr` CLI (standalone and `fz compile`/`fz run`) no longer require
  `--input_variables` when the input files declare no variables. If they
  omit it and the model does declare variables, the CLI now errors out
  listing the variable(s) it found, instead of failing the generic
  "required argument" check before even looking at the input files.

### Formula number formatting (`@{expr | pattern}`)

- Formula format specifiers now support the full `java.text.DecimalFormat`
  subset used by the original Java Funz, not just fixed-decimal patterns:
  `#` digits strip insignificant trailing zeros (`@{3.1 | #.###}` → `3.1`,
  `@{3.0 | #.###}` → `3`) and scientific notation is supported
  (`@{123456.789 | 0.00E00}` → `1.23E05`). `0` digits still zero-pad as
  before (`@{1/3 | 0.0000}` → `0.3333`). Documented in
  `doc/formulas-and-interpreters.md` ("Basic Formula Syntax" → "Number
  Formatting").

### Shared static files across cases (`input_static`)

- `fzr()`/`fzc()`/`fzi()`/`fzd()` gain an `input_static` parameter (CLI
  `--input_static`, repeatable or an inline JSON list): files identical
  across every case (e.g. a shared weather CSV or a large reference
  dataset) that are never templated/substituted, never re-hashed per case,
  and (for relative paths) not duplicated on disk per case. This is a
  function argument, not a model field — the model itself doesn't need to
  know about it.
  - **Absolute path** entries are assumed already present at that same path
    on the calculator side too (shared/mounted storage); fz never copies,
    symlinks, or transfers them - only hashes them (once per `fzr()`/`fzd()`
    call), so `cache://` still reacts if the shared file's content changes.
  - **Relative path** entries are resolved against the cwd `fzr()`/`fzd()`
    was called from, identified by basename, and symlinked into every case's
    result/temp directory (falling back to a real copy if the platform
    doesn't allow symlinks, e.g. Windows without developer mode/admin).
    Explicitly transferred to `ssh://`, `slurm://` (remote), and `funz://`
    calculators, since they live outside `input_path` and wouldn't otherwise
    be found by the normal per-case file transfer.
  - `fzi()` never scans them for `$variables`; `.fz_hash` always includes
    them (once, memoized) so cache matching stays correct.
  - `fzd()` passes `input_static` through unchanged to each iteration's
    internal `fzr()` call.
  - See `doc/core-functions.md` ("fzr" → `input_static`) for the full write-up.
  - `fzr()` now logs a one-time warning (per file, not per case) when an
    `input_path` file has no variables and is at least
    `FZ_STATIC_CANDIDATE_MIN_SIZE` bytes (default 1 MiB), suggesting it be
    passed via `input_static` instead; set `FZ_STATIC_CANDIDATE_MIN_SIZE=0`
    to disable.
  - New `tests/test_static_files.py` (8 tests, `sh://`),
    `tests/test_static_files_ssh.py` (real SFTP transfer over `ssh://` to
    localhost, wired into `ssh-localhost.yml`), and
    `tests/test_static_files_warning.py` (4 tests for the new warning).

### Configurable case directory naming (`case_naming`), thread-safe signal handling

- `fzr()`/CLI `fzr`/`fz run` gain a `case_naming` parameter (`--case_naming`,
  env `FZ_CASE_NAMING`): `"path"` (default, unchanged `var1=val1,var2=val2,...`
  subdirectories), `"hash"` (short content hash of the variable combination),
  or `"index"` (`case_<i>`). `"path"` can exceed filesystem filename length
  limits (~255 chars) with many input variables; `"hash"`/`"index"` avoid
  that. With `"hash"`/`"index"`, a single `cases.csv` manifest is written
  at the results root mapping each case directory to its variables; each
  case's own `info.txt` still has them too, as a fallback if the manifest
  is missing or incomplete. `fzo()` now recovers variable columns from
  whichever is available when a directory name doesn't parse as
  `key=val,...`.
- Fixed: `fzr`/`fzd` installed a `SIGINT` handler unconditionally, which
  raises `ValueError` when called from a non-main thread (e.g. Streamlit
  reruns, a `ThreadPoolExecutor` worker, or a background thread embedding
  fz). Signal handler install/restore is now skipped outside the main
  thread instead of raising.
- `fzd()` now runs its internal per-iteration `fzr()` calls (file-based
  models) with `case_naming="index"` rather than the default `"path"`:
  algorithm-generated design points can carry many variables with long
  float values, so `iter<NNN>/case_<i>/` avoids filename length limits.
  `cache://` matching is by `.fz_hash` content, not directory name, so
  cross-iteration cache reuse is unaffected.

### Multi-objective (vector) objectives in fzd

- `fzd()`'s `output_expression` now also accepts a **list of expressions**:
  each case then yields a list of scalars (one per expression, same order),
  passed as-is to the algorithm's `get_next_design()`/`get_analysis()`.
  A plain string keeps the legacy single-scalar behavior unchanged.
  This completes the vector-output work of #75/#76: #76 reduces vector
  *outputs* to a scalar objective; this change allows the *objective itself*
  to be a vector, enabling native multi-objective algorithms.
- New `evaluate_output_expressions()` in `fz/algorithms.py` (str or list of
  str); XY DataFrame and `Y_<iteration>.csv` gain one column per objective.
- New example algorithm `examples/algorithms/nsga2.py`: NSGA-II (Deb 2002)
  at the fzd plugin format — batch-parallel generations, SBX + polynomial
  mutation, Pareto front written to `nsga2_pareto.csv` and returned in the
  analysis `data` (`pareto_X`/`pareto_F`). Objectives are all minimized;
  negate an expression to maximize. Validated against the analytic Pareto
  front of the Binh-Korn problem (objective-space deviation < 3%).
- 8 new tests in `tests/test_fzd_multiobjective.py`; no regressions on
  `test_fzd.py`, `test_fzd_vector_outputs.py`, `test_algorithm_options.py`,
  `test_algorithm_plugins.py` (85 passed).

### Native shell-free output extraction: python://, jq://, yq://, xpath://

- Model `output` values can now be native Python expressions, marked with the
  `python://` prefix, e.g. `"pressure": "python://grep(r'pressure = (\S+)', 'output.txt')"`.
  Expressions are evaluated in the case result directory with built-in helpers
  (`read`, `lines`, `line`, `grep`, `json_file`, `csv_file`) and the `re`,
  `json`, `math`, `statistics`, `np`, `pd` modules — no bash/grep/awk needed,
  fully portable on Windows without `FZ_SHELL_PATH`.
- New `jq://` output prefix for JSON extraction with the
  [jq](https://jqlang.org/) command-line tool, e.g.
  `"energy": "jq://.energy results.json"`. Requires the `jq` executable on
  `PATH`; no bash/shell otherwise involved.
- New `yq://` output prefix for YAML (and, via extension auto-detection,
  JSON/XML/TOML) extraction with the [mikefarah/yq](https://github.com/mikefarah/yq)
  command-line tool, e.g. `"version": "yq://.metadata.version config.yaml"`.
  Requires the `yq` executable on `PATH`; no bash/shell otherwise involved.
- New `xpath://` output prefix for XML extraction with `xmllint --xpath`
  (libxml2), e.g. `"pressure": "xpath://'//pressure/text()' output.xml"`.
  Requires the `xmllint` executable on `PATH`; no bash/shell otherwise
  involved. The matched text is cast to int/float when possible, like `grep`.
- New `bash://` output prefix to explicitly mark a legacy shell-command
  output, alongside the implicit default (a plain string with no recognized
  prefix is still treated as a shell command, unchanged, for backward
  compatibility). All five forms (`bash://`/implicit, `python://`, `jq://`,
  `yq://`, `xpath://`, plus Python callables) can be freely mixed in the
  same model.
- From the Python API, output values can also be callables receiving the case
  result directory as a `pathlib.Path`.
- `hdf5_file(path, dataset=None)` helper for HDF5 results (optional `h5py`
  dependency); values are converted to native Python types.
- fz is now importable on Windows without bash: the import-time check warns
  instead of raising. Only genuinely shell-dependent features (legacy
  shell-command outputs, `sh://` calculators) raise a helpful error with
  installation instructions at use time; shell-free workflows (`python://`,
  `jq://`, `yq://`, `xpath://`) need no bash at all. A dedicated CI workflow
  (`shell-free-outputs.yml`) exercises these output kinds cross-platform,
  including Windows, without provisioning bash.
- The `python://` prefix also works with `fzo --output-cmd NAME="python://..."`
  on the CLI (as do `jq://`, `yq://`, `xpath://` and `bash://`).

### Vector (array) output support in fzr/fzo

- Output entries can resolve to a Python list, not just a scalar — a
  natural fit for time series, per-node profiles, spectra, etc. Supported
  via `python://grep(..., all=True)`, `csv_file(column=...)`,
  `hdf5_file(dataset=...)`, `jq://`/`yq://` filters selecting an array,
  `xpath://` matching several XML nodes, or a plain shell command printing
  a JSON array. `fzr`/`fzo` store the full list per case unmodified — no
  flattening, truncation or padding, so cases can have vectors of
  different lengths.
- Fixed `xpath://`: an expression matching more than one XML node used to
  return a single string with the matched nodes' text concatenated by
  `xmllint` with no reliable separator, instead of a vector. It now
  returns a list of per-node values (each cast like `grep`'s default);
  single-node and zero-node matches are unaffected (same scalar behavior
  as before).
- New `tests/test_vector_outputs.py` and `examples/vector_outputs_example.md`
  cover vector outputs end-to-end across `fzo`/`fzr`, all extraction forms,
  and fzo/fzr coherence. See `doc/model-definition.md` ("output" → "Vector /
  array outputs") for the full write-up, including the CSV/JSON
  persistence caveat (`to_csv()` stringifies lists; prefer `--format json`,
  `to_pickle`, or `to_parquet` for a lossless round trip).
- `fzd` (design of experiments / optimization) still expects a scalar
  objective per case; vector-output support there is tracked as a
  follow-up.

### Vector-valued outputs as fzd objectives

- `output_expression` (the expression `fzd` evaluates to get its scalar
  objective per case) can now reduce a vector-valued output (a time
  series, a per-node profile, ...) down to that scalar: `sum()`, `len()`,
  `sorted()`, `mean()`, `median()`, `stdev()`, `variance()` join the
  existing math functions and indexing/slicing (`series[-1]`) available in
  `evaluate_output_expression`.
- Referencing a vector-valued output without reducing it (e.g.
  `output_expression="T_series"` on its own) used to fail with a bare
  `float() argument must be a string or a real number, not 'list'`
  `TypeError`. It now raises a clear `ValueError` naming the offending
  output(s) and suggesting a reduction (e.g. `mean(T_series)`); the
  affected point is reported as a failed evaluation (`None`), like any
  other per-case error — it does not stop the run.
- Two *different* vector outputs can be combined in the same expression:
  plain `+` concatenates two lists (`mean(a + b)` pools both before
  averaging), and the new `zip()` helper combines them element-wise, e.g.
  `sqrt(sum((x - y) ** 2 for x, y in zip(sim, ref)) / len(sim))` for an
  RMSE/residual between a simulated and a reference series.
- Fixed a related bug this uncovered: `evaluate_output_expression()` used
  to evaluate with a split globals/locals dict
  (`eval(expr, {"__builtins__": {}}, safe_dict)`), which made any
  generator-expression or comprehension body unable to see the output
  variables or helper functions (Python resolves names inside a nested
  comprehension/genexp scope through *globals* only, never through a
  separately-passed locals dict) — e.g. `max(abs(x - y) for x, y in
  zip(a, b))` used to fail with a spurious `name 'abs' is not defined`.
  Now uses a single combined globals dict, so any output variable or
  helper function works the same whether referenced directly or from
  inside a generator/comprehension body.
- `fzd`'s objective itself is still a single scalar per case (no
  multi-objective / vector-objective optimization) — this only concerns
  reducing a vector-valued model *output* to that scalar.

## Version 1.1 (2026-06-15)

### CLI argument aliases (README forms now work)

- Input/output paths can be passed positionally: `fzi input.txt -m mymodel`.
- New flag aliases matching the documented forms: `--variables` (= `--input_variables`),
  `--calculator` (= `--calculators`, now repeatable), `--results` (= `--results_dir`),
  `--output` (= `--output_dir`).
- Inline model definition without `--model`: `--varprefix`, `--formulaprefix`, `--delim`,
  `--commentline`, `--interpreter`, and repeatable `--output-cmd NAME=COMMAND`. When
  combined with `--model`, the inline flags override the loaded model definition.
- All canonical flags and short options are unchanged; `--model` is no longer required
  (defaults: varprefix `$`, formulaprefix `@`, delim `{}`, commentline `#`).

### Calculator discovery fixes

- `fzd` with `calculators` omitted now auto-discovers installed calculator aliases bound
  to the model id, exactly like `fzr`. Previously it resolved calculators before reading
  the model id, producing an empty `sh://` command and failing every case.
- `fzr` (and thus `--calculators <alias>` on the CLI) now accepts calculator dicts; bare
  alias names resolved from `.fz/calculators/` were previously rejected with a TypeError.
- `fzd` docstring corrected: `analysis_dir` defaults to `"analysis"` (the CLI uses
  `results_fzd`).

### Directory-tree inputs reach the calculator intact

- Per-case staging now copies subdirectories recursively in **both** directions
  (compiled inputs → run dir, and run outputs → results dir). Previously only top-level
  files were copied, so any code whose input is a directory tree (e.g. an OpenFOAM case
  with `system/`, `constant/`, `0/`) ran without its subdirectories and any output written
  into a subdirectory never reached the output parser. Added a regression test that runs a
  case with an input subdirectory and an output subdirectory.

### fzd CLI execution fix

- The `fzd` command and the `fz design` subcommand were unusable: both passed
  `results_dir=` and the algorithm options as `**kwargs` to core `fzd()`, which accepts
  `analysis_dir` and `algorithm_options` instead — so every invocation failed immediately
  with `TypeError: fzd() got an unexpected keyword argument 'results_dir'`. Both call
  sites now map to the correct parameters. Added regression tests that exercise the `fzd`
  CLI and the `fz design` subcommand (only the Python API was covered before, which is why
  this shipped).

### fzd input-flag aliases (consistency with fzi/fzc/fzr)

- `fzd` and `fz design` now accept `--input_path` (alias of `--input_dir`) and
  `--input_variables`/`--variables` (aliases of `--input_vars`), so the input flags read
  the same across all commands. The original `--input_dir`/`--input_vars` and `-i`/`-v`
  still work. (`fzd` still has no `--format`: it prints a convergence summary and writes
  the design/analysis under `--results_dir`.)

### CLI hardening for scripting and AI agents

- Log messages (`FZ_LOG_LEVEL`) and progress output now go to **stderr** instead of
  stdout, so `fzr ... --format json > results.json` produces clean, parseable data.
- The progress bar/spinner now writes to stderr and is automatically disabled when
  stderr is not a TTY (piped or redirected output), in addition to CI environments.
- `fzr` now exits with code 1 when **no case succeeded** (all cases `error`/`failed`/
  `interrupted`), so shell scripts can detect total failure without parsing output.
  Partial success still exits 0; per-case status remains in the `status` column.

### Documentation

- Two worked skill examples in `skills/examples/`: a Newton-cooling calibration (reuse the
  Modelica wrapper + brent algorithm) and an OpenFOAM dam-break random-sampling study
  (author the wrapper *and* the algorithm from scratch). The latter is validated end to end
  against OpenFOAM v2412.
- Skill guidance hardened from running those examples: model-vs-calculator distinction,
  directory-tree (case-based) codes, locale-safe (`LC_ALL=C`) output parsing, runner-script
  invocation gotchas, the `fzd` flag divergence, and a common-failures table.
- New Agent Skill in `skills/fz/` for AI coding agents (Claude Code and compatible),
  with a condensed API/CLI reference, fzd algorithm guide, and code-wrapper guide
  (`code-wrapper.md`).
- The repo is now a Claude Code plugin marketplace (`.claude-plugin/`): install the skill
  from inside Claude Code with `/plugin marketplace add Funz/fz` + `/plugin install fz@funz`.
- New `llms.txt` documentation index and `CLAUDE.md` contributor guide.

## Version 1.0 (2026-04-27)

### New Features

#### `fzd` — Batch Deduplication
- Duplicate design points proposed by an algorithm within the same iteration are now evaluated only once; results are re-mapped to all occurrences, preventing redundant computations.

#### `fzd` — Cross-Iteration Caching
- Results from previous iterations are automatically prepended as `cache://` entries before user-supplied calculators. A point evaluated in iteration 2 is never re-run in iteration 5.

#### `fzd` — Re-Run Resume
- If `analysis_dir` already exists when `fzd` starts it is renamed with a timestamp suffix (e.g., `analysis_2026-04-27_10-30-00`). The renamed directory's iteration subdirectories are added to the cache automatically, so a re-run with different options benefits from all prior computations.

### Bug Fixes

#### Formula variable prefix fix (`interpreter.py`)
- `evaluate_formulas` previously hardcoded `$` when replacing variables inside `@{...}` expressions. It now correctly uses the model's configured `varprefix` (and `var_delim`), matching the behaviour of `evaluate_single_formula`.

---

## Version 0.9.1 (2026-01-25)

### New Features

#### `fzl` Command - List and Validate Models/Calculators
- **New CLI command**: `fzl` (or `fz list`) for listing and validating installed models and calculators
- Supports glob patterns for filtering: `fzl --models "perfect*" --calculators "ssh*"`
- Validation mode with `--check` flag to verify model/calculator integrity
- Multiple output formats: JSON, Markdown (default), Table
- Shows supported calculators for each model
- Example usage:
  ```bash
  fzl --models "*" --calculators "*" --check --format markdown
  ```

#### Enhanced Calculator Support

**SLURM Workload Manager Integration**
- New calculator type: `slurm://[user@host[:port]]:partition/script`
- Supports both local and remote SLURM execution
- Local: `slurm://:compute/bash script.sh`
- Remote: `slurm://user@cluster.edu:gpu/bash script.sh`
- Automatic partition scheduling and job management
- Interrupt handling (Ctrl+C terminates SLURM jobs)

**Funz Server Protocol Support**
- New calculator type: `funz://[host]:<port>/<code>`
- Compatible with legacy Java Funz calculator servers
- TCP socket-based communication with reservation/unreservation
- Automatic file upload/download
- UDP discovery support for automatic server detection
- Example: `funz://:5555/R` or `funz://server.example.com:5555/Python`
- See `context/funz-protocol.md` for detailed protocol documentation

#### Shell Path Configuration (FZ_SHELL_PATH)
- **New environment variable**: `FZ_SHELL_PATH` for custom binary resolution
- Overrides system PATH for shell commands in models and calculators
- Essential for Windows users with MSYS2, Git Bash, or custom tool locations
- Format: Semicolon-separated on Windows, colon-separated on Unix/Linux
- Example: `SET FZ_SHELL_PATH=C:\msys64\usr\bin;C:\msys64\mingw64\bin`
- Automatic `.exe` extension handling on Windows
- Binary path caching for performance
- See `context/shell-path.md` for implementation details

#### R Interpreter Support
- **Formula evaluation with R**: Set interpreter to "R" for statistical computing
- Configure via `model["interpreter"] = "R"` or `set_interpreter("R")`
- Supports R statistical functions: `mean()`, `sd()`, `median()`, `rnorm()`, etc.
- Multi-line R function definitions in formula context
- Requires `rpy2` package and R system installation
- Example:
  ```text
  #@ samples <- rnorm($n, mean=$mu, sd=$sigma)
  Mean: @{mean(samples)}
  ```
- See `examples/r_interpreter_example.md` for installation guide

#### Variable Default Values
- **New syntax**: `${var~default}` for specifying default values
- Falls back to default when variable not provided in `input_variables`
- Useful for configuration templates with sensible defaults
- Example: `${host~localhost}`, `${port~8080}`
- Warning issued when default value is used
- See `examples/variable_substitution.md` for comprehensive documentation

#### Old Funz Syntax Compatibility
- Support for legacy Java Funz variable syntax: `?var` (equivalent to `$var`)
- Backward compatibility for existing Funz users migrating to Python
- Automatic detection and replacement
- Example: `Temperature: ?T_celsius` → `Temperature: 25`

#### Progress Callbacks
- **New callback system** for monitoring execution progress
- Callback functions receive events: `case_start`, `case_complete`, `case_failed`
- Real-time progress tracking for long-running calculations
- Custom progress bars, logging, or UI updates
- Example:
  ```python
  def progress_callback(event_type, case_info):
      if event_type == "case_complete":
          print(f"✓ Case {case_info['case_name']} done")
  
  fzr(..., callbacks=[progress_callback])
  ```

### Improvements

#### Enhanced Argument Parsing
- CLI arguments now support three formats:
  1. **Inline JSON**: `--model '{"varprefix": "$"}'`
  2. **JSON file**: `--model model.json`
  3. **Alias**: `--model perfectgas` (loads from `.fz/models/perfectgas.json`)
- Automatic detection with fallback and helpful error messages
- Better type validation with detailed warnings
- Consistent behavior across all CLI commands

#### Calculator-Model Compatibility
- Automatic validation that calculators support specified models
- Prevents incompatible calculator/model combinations
- Clear error messages when model not supported by calculator
- Alias resolution for both models and calculators

#### Timeout Configuration
- Flexible timeout settings at multiple levels:
  - Environment variable: `FZ_RUN_TIMEOUT` (default: 600 seconds = 10 minutes)
  - Model configuration: `model["timeout"]`
  - Calculator URI: `sh://script.sh?timeout=300`
- Per-calculator timeout overrides
- Default timeout handling for long-running calculations

#### Better Error Handling
- Comprehensive error messages with context
- Automatic help display on TypeError (missing/wrong arguments)
- Detailed warnings for argument parsing failures
- Stack trace preservation for debugging

#### Code Quality & Sanitization
- Extensive code cleanup and refactoring
- Improved type hints and docstrings
- Better separation of concerns
- Enhanced test coverage (100+ new tests)
- Fixed unsafe bash command replacement vulnerabilities

### Testing & CI

#### New Test Suites
- `test_funz_protocol.py` - Comprehensive Funz protocol tests (TCP/UDP)
- `test_funz_integration.py` - End-to-end Funz server integration
- `test_slurm_runner.py` - SLURM workload manager tests
- `test_shell_path.py` - Shell path resolution tests
- `test_interpreter_r.py` - R interpreter tests
- `test_interpreter_default_values.py` - Default value substitution tests
- `test_calculator_discovery.py` - Calculator/model discovery tests
- `test_callbacks.py` - Progress callback tests
- `test_no_*.py` - Edge case tests (no models, no calculators, no formulas, etc.)

#### CI/CD Enhancements
- GitHub Actions workflow for SLURM testing
- Funz calculator integration CI workflow
- Windows CI improvements with better error handling
- More robust test fixtures and cleanup

### Documentation

#### New Documentation Files
- `context/funz-protocol.md` - Funz protocol and UDP discovery guide
- `context/shell-path.md` - Shell path configuration details
- `context/` directory - Modular documentation for different aspects:
  - `INDEX.md` - Documentation overview
  - `core-functions.md` - API reference for fzi, fzc, fzo, fzr
  - `calculators.md` - Calculator types and configuration
  - `model-definition.md` - Model structure and aliases
  - `formulas-and-interpreters.md` - Formula evaluation guide
  - `parallel-and-caching.md` - Performance optimization
  - `quick-examples.md` - Common usage patterns
  - `syntax-guide.md` - Input template syntax reference

#### Updated Documentation
- README.md - Added sections for:
  - FZ_SHELL_PATH configuration
  - R interpreter support
  - Variable default values
  - SLURM calculator usage
  - Funz server integration
  - Progress callbacks
  - Old Funz syntax compatibility
- Examples:
  - `examples/r_interpreter_example.md` - R setup and usage
  - `examples/variable_substitution.md` - Default values guide
  - `examples/shell_path_example.md` - Shell path configuration
  - `examples/java_funz_syntax_example.py` - Legacy syntax examples
  - `examples/fzi_formulas_example.py` - Formula evaluation examples
  - `examples/fzi_static_objects_example.py` - Static object examples

### Bug Fixes

- Fixed Windows path separator handling in file operations
- Fixed unsafe bash command string replacement (security issue)
- Fixed PATH environment variable not respecting FZ_SHELL_PATH priority
- Fixed SLURM URI parsing for local execution (`:partition` prefix required)
- Fixed scalar value result extraction in various contexts
- Fixed calculator XML configuration for Funz integration
- Fixed missing JSON files during model/plugin installation
- Fixed OSError handling in Windows script execution
- Fixed R interpreter initialization and expression evaluation
- Fixed cache matching when outputs are None
- Fixed directory structure creation when no input variables specified

### Breaking Changes

- **fzr directory structure**: Now creates subdirectories in `results_dir` as long as any `input_variable` is set up
  - No subdirectories only when `input_variables={}`
  - More consistent with user expectations
  - Better organization for parametric studies

### Deprecations

None in this release.

---

## Version 0.9.0 (2025-10-16)

### New Features

#### Model Plugin Manager
- **New commands**: `fz install`, `fz uninstall`, `fz list` for model management
- Automatic installation from GitHub repositories (default: `gh/Funz/fz-<model>`)
- List installed models and calculators
- Remove unwanted models

#### Progress Visualization
- **Progress spinner**: Real-time display of case execution progress
- Shows completed/total cases during parametric runs
- ETA estimation for long-running calculations

#### Enhanced Interrupt Handling
- **Windows compatibility**: Fixed interrupt handling on Windows platforms
- **SSH interrupt support**: Graceful shutdown for remote SSH calculations
- Better cleanup of resources on Ctrl+C

#### CLI Improvements
- Enhanced command-line interface consistency
- Better JSON argument parsing for Windows PowerShell
- Improved error messages and help text

### Changes

#### Default Delimiter Change
- **Breaking**: Default formula delimiter changed from `()` to `{}`
- Old: `@(expression)`
- New: `@{expression}`
- More consistent with other template engines and reduces conflicts

### Bug Fixes

- Fixed Windows/CLI workflow JSON parsing issues
- Improved calculator alias hostname handling
- Better handling of edge cases in parallel execution

### Development

- Version stamping in CI workflow
- Synchronized logging level with config
- Version info displayed in config summary

---

## Version 0.8.0 (2025-10-12)

### Core Features (Initial Public Release)

- Four core functions: `fzi`, `fzc`, `fzo`, `fzr`
- Command-line interface with dedicated commands (`fzi`, `fzc`, `fzo`, `fzr`)
- Parametric study automation with Cartesian product
- Parallel execution with thread pool
- Smart caching based on input file hashes
- Retry mechanism with calculator fallback
- Remote execution via SSH
- Interrupt handling (Ctrl+C) with graceful shutdown
- DataFrame output with automatic type casting
- Formula evaluation with Python interpreter
- Model and calculator aliases
- Comprehensive test suite
- BSD 3-Clause License

### Calculator Types

- Local shell execution (`sh://`)
- SSH remote execution (`ssh://`)
- Cache calculator (`cache://`)

### Model Definition

- Variable substitution with `$var` syntax
- Formula evaluation with `@(expression)` syntax (changed to `@{expression}` in 0.9.0)
- Comment-based formula context
- Output command specification
- Model aliasing with JSON files

### Installation

- PyPI package: `funz-fz`
- pipx support for CLI tools
- Optional dependencies: `paramiko`, `pandas`

---

For detailed information, see:
- README.md - User guide and examples
- context/ - Modular documentation by topic
