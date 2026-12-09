# Admin console

`jabs-sync-agent` (or `.venv/bin/python -m app admin`) opens a full-screen console for the person administering the agent: everything the [commands](usage.md#commands) do. Switch tabs with `1` to `6` or the mouse; the footer lists the keys for the current tab; `r` refreshes and `q` quits. It starts even when `config.yaml` is broken, so you can fix it there.

| Tab | What you can do |
| --- | --- |
| 1 Jobs | Each job's pairs, schedule, next run, last result and whether it is running now. **Dry run** (`d`) or **Sync now** (`s`) runs the job in a window that streams rsync's output, with a Stop button. **Stop** (`t`) ends a job running anywhere on this machine, gracefully. Edit a job file (`e`), create one by choosing a template (`n`), give old job files an id (`i`) or delete one (`x`: you type its name to confirm; synced files stay where they are) |
| 2 Verify | Every pair with its paths. Quick verify (`v`), deep verify (`d`, asks first) or verify all jobs (`a`) without syncing |
| 3 Files | Check `config.yaml`, `.env`, `common_exclude.yaml`, every job file and each remote's password file (`secrets/NAME.secret`), and edit any of them in your system editor (`$VISUAL`, `$EDITOR`, else the system default such as nano). A file is validated when you leave the editor: edit again, revert or keep. Create the missing password files with `c`; saving a `config.yaml` that adds a remote offers to do it. The agent reads its files at the start of every run, so a valid edit applies at the next tick; if the service needs a directory it was not given (a new destination or `backup_dir`), it offers to reinstall the units. |
| 4 Diagnostics | Run the tick now, send a test mail, test the dashboard link (sends one heartbeat), test the remotes, show the schedule state, list the writable directories, reset the schedule state (typed confirmation) |
| 5 Service | State of the service and timer; start (runs a tick now), stop, enable or disable the timer, install the units the first time or reinstall them with the options already in use (all through `sudo`), update to the newest release; the journal of the selected unit follows it, with a range (1 hour to 30 days, 24 hours by default; `o` widens it), a minimum priority and a filter (`/`: case-insensitive text or a regular expression, applied at once to the loaded lines); `f` pauses or resumes following (scrolling up pauses, End resumes); lines are not wrapped; colour codes a program prints are kept |
| 6 Docs | Read the install's Markdown files (the README and this `docs` directory); links between documents work and `b` goes back |

## Running jobs

A run started from the console is the same job run the timer starts, so it takes the same job lock (a job that is already running is refused), reports to the dashboard and emails on failure. A dry run is still reported to the dashboard, marked `[DRY RUN]`. When the run unit is installed (`deploy/install.sh`), the console starts the run as a service with `sudo systemctl start`, so it has the same privileges as the timer (including `--read-all`); the window then shows the run's journal, and Stop asks systemd to stop it (an interrupt, so the run ends as stopped). That run belongs to systemd, so closing the console does not stop it; the Jobs tab's Stop (`stop JOB`) still ends it gracefully. Without the run unit, a run is a child of the console with this account's own permissions, and closing the console stops it.

## Who may run it

Run it as the user that owns the install; it refuses to start as root when the install belongs to someone else, because root-owned state files would stop the service from writing its own data. The installed `jabs-sync-agent` command does this for you. Units are found by their working directory; if that fails, pass `--unit jabs-sync-agent`. Administrative actions are recorded in the journal as `jabs-admin`. It needs the `textual` package, installed by `./setup.sh`.
