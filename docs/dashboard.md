# Dashboard integration (optional)

Set `JABS_DASHBOARD_URL` and `JABS_AGENT_KEY` in `.env` (register the agent on the dashboard host with `.venv/bin/python -m app agent add NAME`). Leave them empty, or set `dashboard.enabled: false` in `config.yaml`, to run standalone; `jabs-sync-agent config` says which mode is active.

The dashboard receives each run's start, stages, progress about every 5 seconds, completion and verify result and a heartbeat on every tick, and with each tick each job's schedules (disabled ones too) and pairs (source and destination), which the Agents page lists. Every event carries the job's `job_id` and the pair's name as `target_id`; `job_name` and the `job:pair` label are display text, so renaming a job changes only what is shown. Every request carries the machine's **hostname** (`hostname:` in `config.yaml`, else the system name). Dashboard problems are logged and never change a sync's result.
