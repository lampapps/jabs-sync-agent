# JABS Sync Agent

A JABS (Just Another Backup Script) agent that mirrors directories with [rsync](https://rsync.samba.org/) on a schedule, verifies the mirror, emails failures, and can report to a JABS dashboard. It replaces `local_sync_agent` and `nas_sync_agent`: a pair can mirror between local or NFS-mounted paths, or to and from a NAS that runs an rsync daemon (for example over Tailscale).

- **Command line, config files and an admin console.** There is no GUI on the agent; everything you watch lives on the dashboard. `python -m app admin` is a full-screen console for administering it.
- **Runs standalone.** Without a dashboard it syncs, verifies and emails exactly the same. The dashboard is optional.
- **Scheduled by a systemd timer**, not cron. A timer runs `python -m app tick` every 5 minutes; the tick decides which jobs are due.
- **One way.** Each pair mirrors a source directory into a destination directory.
- **Can stop at a clock time.** A job's `stop_at` ends the run at, say, 07:00 and the next run resumes where it stopped.

## Requirements

- Python 3.11 or newer with `python3-venv`
- `git`, to install and update
- [rsync](https://rsync.samba.org/) 3.x
- systemd, for the timer (without it, run `python -m app tick` from anything that can run a command every few minutes)
- Optional: a JABS dashboard (`dashboardv2`) to report to; it must be 0.5.0 or newer (the agent talks to its `/api/v2/` endpoints and identifies jobs by id)

## Install

On a Debian or Ubuntu host, download the script, read it, and run it as root. It asks before it installs anything:

```bash
curl -fsSLO https://raw.githubusercontent.com/lampapps/sync_agent/main/deploy/bootstrap.sh
less bootstrap.sh
sudo bash bootstrap.sh
```

It installs the prerequisites, creates the `jabs` account, clones the newest release into `/opt/jabs-sync-agent`, sets up the virtual environment and installs the `jabs-sync-agent` command. Then, from any administrator account:

```bash
jabs-sync-agent
```

opens the admin console: edit `.env` and `config.yaml` (Files tab; adding a remote offers to create its password file), add a job (Jobs tab, `n`, choose a template), dry-run it, and install the timer (Service tab, `i`). [Installing](docs/install.md) has the steps, the script's options, and a manual install.

To move to a newer release later: `jabs-sync-agent update` (see [Updating](docs/updating.md)).

## Documentation

| Topic | What it covers |
| --- | --- |
| [Installing](docs/install.md) | The bootstrap script, configure and start, manual install, `deploy/install.sh`, running as a dedicated user |
| [Updating](docs/updating.md) | Release tags, the `update` command, what an update checks and undoes |
| [Configuration](docs/configuration.md) | Config files, secrets, job templates, job identity |
| [Remotes](docs/remotes.md) | rsync daemon remotes, their password files, transfers with a NAS |
| [Commands before and after a job](docs/hooks.md) | `pre_backup` and `post_backup` |
| [Usage](docs/usage.md) | Scheduling, stopping at a clock time, every command, verifying, backup directory |
| [Admin console](docs/admin-console.md) | The six tabs, running jobs, who may run it |
| [How it works](docs/how-it-works.md) | Pairs, safety checks, stopping, state |
| [Dashboard integration](docs/dashboard.md) | What is reported to the JABS dashboard |
| [Email alerts](docs/email-alerts.md) | When mail is sent and how to set it up |
| [Security](docs/security.md) | Passwords, secrets, the sandbox |
| [Logs and troubleshooting](docs/troubleshooting.md) | Reading the journal, common problems |

## Development

```bash
./setup.sh --dev
.venv/bin/python -m pytest -q
```

The tests that run rsync are skipped when rsync is not installed. See [AGENTS.md](AGENTS.md) for the layout and conventions.

## License

MIT, see [LICENSE.md](LICENSE.md).
