# Usage

## Scheduling

Each job lists schedules as 5-field cron expressions (`schedules: [{cron: "0 2 * * *", enabled: true}]`). They are evaluated by the agent, and no cron daemon is involved.

- The agent remembers, per job and expression, the latest scheduled time it has served. A newer slot is due.
- **A missed run happens once at the next tick**, for example after the machine was off or while another sync was still running. Several missed slots still mean one run.
- A job seen for the first time only gets a baseline, so installing never starts a surprise sync.
- Several schedules of one job that are due together run it once.
- Jobs run one after another within a tick, and a job already running (a manual `run`) is skipped.

The tick every 5 minutes means a job starts up to 5 minutes after its scheduled time. For tighter timing change `OnCalendar` in `deploy/agent.timer` and run `deploy/install.sh` again.

## Stopping at a clock time

`stop_at: "HH:MM"` in a job (local time) ends the job at the next such time after it starts, for example to keep a long transfer off the network during the working day. It works like `stop JOB`: rsync keeps its partial file, the dashboard shows the run as `stopped`, no alert is sent, and the next scheduled run resumes. If the machine was off and a slot is picked up after its stop time has passed, that slot is skipped instead of starting a run that would stop at once. The deadline applies to manual `run` too, and only to its own job.

## Commands

Run as `jabs-sync-agent <command>` (or `.venv/bin/python -m app <command>` from the install directory).

| Command | Purpose |
| --- | --- |
| `config` | Validate `config.yaml` and the job files; shows whether the dashboard is in use |
| `admin [--unit NAME]` | Open the interactive [admin console](admin-console.md) |
| `tick` | Run what is due and report to the dashboard (the timer does this) |
| `run JOB [--dry-run]` | Run one job now (JOB is its id, name, file name or path); `--dry-run` still reports to the dashboard |
| `stop JOB` | Ask a running job to stop gracefully; it resumes on its next run |
| `verify [JOB] [--deep]` | Compare source and destination without syncing; `--deep` reads file content (slow) |
| `jobs` | Each job's next scheduled run and last result |
| `job new NAME` | Create `config/jobs/NAME.yaml` from the `full` template with a new job id and its schedule disabled (the console's New job lets you choose any template) |
| `job adopt [FILE ...]` | Give job files that have no `job_id` one (every file in `config/jobs` by default); needed once after upgrading from 0.9 |
| `testmail` | Send a test email with the SMTP settings |
| `remotes` | Connect to every remote in `config.yaml` and report whether it works |
| `secrets` | Create the empty password file (`chmod 600`) of each remote that lacks one and list which still need a password; see [Remotes](remotes.md) |
| `paths` | Print the directories the agent must be able to write |
| `reset --yes` | Delete lock files and the schedule state (never synced data or your config) |
| `update [--check] [--to TAG] [--yes] [--force] [--no-units]` | Install the newest release (a `vMAJOR.MINOR.PATCH` git tag), or only check for one; see [Updating](updating.md). Works even when the config is broken |

## Verifying a mirror

A cheap quick verify (an rsync dry run comparing size and mtime only, no file content read) runs after every pair's sync unless `verify_after_sync` is false. `verify --deep` reads and compares file content on both sides, so it is slow and never runs automatically. A failing verify is reported and emailed but does not fail the sync that just finished.

## Backup directory

With `backup_dir` set, a file the sync would overwrite or delete on the destination is moved to `<backup_dir>/<job_pair>/<YYYYMMDD_HHMMSS>/` instead of being lost. `backup_dir_retention_days` removes those per-run directories after the given age (checked after each real sync); 0 keeps them forever. A pair can set its own `backup_dir`.
