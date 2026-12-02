# JABS Sync Agent

Mirrors directories with rsync on a systemd timer; optionally reports to a JABS dashboard. Standalone-capable: everything works without a dashboard. Command line, config files and a Textual admin console. It replaces `local_sync_agent` and `nas_sync_agent`. The shared JABS rules (API, secrets, `VERSION`, tests, README layout) are in [../dashboardv2/AGENTS.md](../dashboardv2/AGENTS.md); read its "JABS-wide conventions" section first.

## Rules

- The dashboard is optional. `app/dashboard.py` is the only module that talks to it, and every method is a no-op when `JABS_DASHBOARD_URL` or `JABS_AGENT_KEY` is unset (or `dashboard.enabled: false`). A dashboard or email failure never changes a sync's result and never raises.
- `app/rsync.py` is the only module that runs the `rsync` binary. Never put a credential on a command line or in a log.
- API contract with the dashboard: `POST /api/v2/heartbeat`, `/api/v2/events` and `/api/v2/jobs` (one target per pair). Every payload carries `hostname`. See `../dashboardv2/docs/AGENTS_API_GUIDE.md`. Identity is by id: every event and jobs entry carries the job's `job_id`; a pair is a target identified by its name within the job (`target_id` = the pair's resolved name, so never rename one casually) and `job_name`/`target_label` (`job_name:pair name`) are labels only. One `job_run_id` is shared by all pairs of a run. State and lock files are keyed by `job_id`, never by a name. A job file must have a valid, unique `job_id`: the loader rejects one without (naming `job adopt`) and the template's nil-UUID placeholder.
- A stop (`stop`, `SIGTERM`, `Ctrl-C`) is not an error: report it as `stopped`, send no alert, and let the next run resume through `--partial-dir`. A stop must never leave a pair showing as running.
- Never delete or overwrite data outside a pair's destination and its `backup_dir`. A source and a destination must not contain each other (`--delete` would destroy data), and no pair of a job may write where another reads or writes (`endpoint.overlap`, checked in `config.py`).
- A pair side is a local absolute path or `remote:path` (`app/endpoint.py`); remotes are rsync daemons declared in `config.yaml`. Never put a remote's password anywhere but its password file (`--password-file`): by default `secrets/<remote name>.secret` (chmod 600 in a chmod 700 directory, gitignored, created empty by `python -m app secrets` / `passwords.ensure_files`, never overwritten), or the absolute `password_file` the user set, which the agent never creates or changes. `app/passwords.py` owns where these files are and whether rsync can use them (missing, readable by others, empty); the runner and `remotes` check it before rsync starts. Never allow a remote on both sides of a pair. Keep the delete guards (`refuse_empty_source`, `max_delete`): a dropped mount must not wipe a destination.
- `stop_at` is a per-job deadline that stops only its own job (a linked `StopRequest`) and is reported as `stopped`; `schedule.due_jobs` skips a slot whose window has already closed.
- Scheduling is by systemd timer running `python -m app tick`; there is no cron and no daemon. Due-ness is state based (`app/schedule.py`), so it is correct at any tick interval.
- Install and update (shared JABS rules in [../dashboardv2/AGENTS.md](../dashboardv2/AGENTS.md)): `deploy/bootstrap.sh` (account, prerequisites, clone at the newest tag, `setup.sh`, command), `deploy/install.sh` (units and the `/usr/local/bin/NAME` command from `deploy/command.sh`) and `app/update.py` are named after the agent (`NAME`, default `jabs-sync-agent`) and share nothing with another agent except the `jabs` account and its groups; keep them idempotent. Only the identity block at the top of `bootstrap.sh` is agent-specific; `snapshot_agent` has the same scripts.
- An install sits at a release tag (`vMAJOR.MINOR.PATCH`, equal to `VERSION`) on a detached HEAD, and `update` only moves between tags. It never discards local changes, never runs while a job runs (without `--force`), undoes itself when `setup.sh` or the config check fails, and never installs on its own: the tick only records that a newer tag exists (`update.check`). A file a user edits (`config/*.yaml`, `.env`, `secrets/`) must be untracked with an `*.example.*` beside it where it has a template, or updates would block on it.

## Stack and layout

- Python 3.11+, pydantic (config only), PyYAML, croniter, portalocker, requests, python-dotenv, textual (admin console only). Do not add dependencies without asking.
- `app/__main__.py` is the CLI (`python -m app <command>`); prefer a new subcommand over a shell script. Shell is only `setup.sh`, `deploy/bootstrap.sh`, `deploy/install.sh` and the `deploy/command.sh` template.
- `app/admin/` is the Textual admin console (`python -m app admin`). Every CLI subcommand must also be doable there: add it to `admin.COVERAGE` and register the action id in a tab's `ACTIONS` (`TestParity` in `tests/test_admin_support.py` fails otherwise). The reverse is not required: console-only features need no CLI equivalent. Keep logic in `app/ops.py` so the CLI and console share it; verifies go through `python -m app ...` child processes so they behave exactly like the CLI, and job runs go through the run unit when it is installed (below). Textual is imported lazily so `tick` and `run` never load it.
- `app/config.py`: pydantic models for `config/config.yaml` and `config/jobs/*.yaml` (`pairs`, `rsync` options); `settings.py` holds paths and env access, read at call time.
- `app/runner.py` runs one job; `app/tick.py` is the periodic work (isolated tasks, including the daily update check); `app/update.py` is the git-tag update shared by the `update` command and the console's Service tab (it works when the config is broken); `app/state.py` is `data/state.json`; `app/ops.py` holds what the CLI and the console share; `app/mailer.py`, `app/kuma.py`, `app/locking.py`.
- Systemd units are templates in `deploy/`, rendered by `deploy/install.sh`.
- Manual runs from the console go through `deploy/agent-run@.service` (instance `<job_id>.<run|dry>`, see `app/rununit.py`), started with `sudo systemctl` so they have the timer's capabilities; the hidden `run-unit` subcommand is its `ExecStart`, and `app/admin/unitfollow.py` follows its journal. Without the template unit the console runs the job as its own child.
- Config examples are `config/config.example.yaml` and the job templates in `config/templates/` (`full`, `minimal`); keep them listing every setting, with comments (`tests/test_config.py` checks). `setup.sh` creates no job. A template keeps the nil placeholder `job_id`, `job_name: "example"`, a `# Template: description` line near the top and every schedule disabled (`TestEveryTemplate` checks each file); `ops.new_job(name, template)` fills them in, the console's New job always asks which template, and `job new NAME` uses `full`.

## Conventions

- PEP8, `snake_case` / `PascalCase` / `UPPER_SNAKE_CASE`, type hints on signatures.
- Narrow exceptions only; a broad `except Exception` needs `# pylint: disable=broad-except` and a reason. No `sys.exit()` outside `__main__`.
- Logging goes to stderr (journald); do not add log files. Level is DEBUG when `ENV_MODE=development`. Use `logging.getLogger(__name__)`.
- Secrets only via `.env`, and remotes' passwords in their `secrets/` files.
- The agent's version is the `MAJOR.MINOR.PATCH` in the root `VERSION` file (read by `app/settings.py`); never write it anywhere else. Every commit bumps it and starts its message with the new number (see `../dashboardv2/AGENTS.md`).

## Testing

- pytest (`requirements-dev.txt`): `.venv/bin/python -m pytest -q`. Tests use the `home` fixture so the real config, `.env` and state are never touched; the rsync tests run the real binary on temporary directories and a real `rsync --daemon` on loopback (`tests/test_remotes.py`), and are skipped when rsync is missing.
- Add or update tests with every non-trivial change.
