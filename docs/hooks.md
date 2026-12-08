# Commands before and after a job

A job can run commands before it syncs (`pre_backup`) and after it (`post_backup`): mount a share, wake a NAS or check it is reachable, then tell something it is done. They are set per job in `config/jobs/NAME.yaml` and nowhere else: not globally, and never from the dashboard. They wrap the whole job, not each pair.

```yaml
pre_backup:
  - command: ["/usr/local/bin/wake-nas.sh"]
    timeout: 120
  - command: ["/usr/local/bin/check-nas.sh"]
post_backup:
  - command: ["/usr/local/bin/after-sync.sh"]
    on_failure: ignore
```

| Key | Meaning |
| --- | --- |
| `command` | The program and its arguments, as a list. Required. The program is an absolute path (usually a script) or a bare name found on `PATH`; `./x.sh` is refused. |
| `timeout` | Seconds before the command and everything it started are killed. Default 300. |
| `on_failure` | `abort` (default) or `ignore`. |
| `output` | Absolute file that receives the command's stdout. It is replaced only when the command succeeds, and its folder is created if needed. The file name (not the folder) may hold `strftime` date codes, e.g. `report-%Y-%m-%d.txt`, expanded when the hook runs; old files are not deleted (see the Immich example for pruning). |
| `dir` | Absolute working folder for the command: created if needed, added to the unit's writable directories and passed as `JABS_HOOK_DIR`. Use it for any command that writes files, so the folder is set once. |
| `writable` | Absolute folders the command writes to itself (not through `output`). They are added to the unit's writable directories. |
| `run_on_dry_run` | Run on a dry run too. Default `false`: a dry run skips the commands. |

## How it runs

- Commands run in order, **without a shell**, as the service user. For pipes or `&&` write `["sh", "-c", "a | b"]` or use a script.
- **Pre** commands run once, after the job's lock is taken and before the first pair. A failing command (non-zero exit, timeout, cannot start) fails the job: nothing is synced, every pair is reported as failed to the dashboard with the reason, an error email is sent and later pre commands are skipped. With `on_failure: ignore` the failure is only a warning in the log.
- A stop (`stop_at` or `stop JOB`) during a pre command kills it and ends the run as stopped, not failed.
- **Post** commands run after the last pair, whatever the result, while the job lock is still held. All of them run and a stop request does not interrupt them, so they can clean up. A failure is logged and emailed but never changes the job's result, the dashboard record or the Uptime Kuma ping. A job that failed in a pre command still runs its post commands.
- The last 4 KB of a command's output is written to the journal, indented with `|`.
- The environment is minimal: `PATH`, `HOME`, `USER`, `LOGNAME`, `LANG`, `LC_ALL`, `TZ` and the variables below. The secrets in `.env` are not passed on.

| Variable | Value |
| --- | --- |
| `JABS_JOB_ID`, `JABS_JOB_NAME` | The job's id and display name |
| `JABS_HOOK` | `pre` or `post` |
| `JABS_DRY_RUN` | `1` on a dry run, else `0` |
| `JABS_HOOK_DIR` | The hook's `dir`, when set |
| `JABS_RESULT` | Post only: `ok`, `failed` or `stopped` |

## Example: dump the Immich database before syncing its library

The `immich` [template](configuration.md#job-templates) mirrors Immich's library folder and first runs [hooks/immich-db-dump.sh](../hooks/immich-db-dump.sh), which runs `pg_dumpall` inside the database container and writes the gzipped dump into the hook's `dir`, a folder inside the source, so the pair copies it together with the library. The database user is read from the container, so no password is stored. The service user must be in the `docker` group (root-equivalent, so grant it knowingly), and `dir` must be a folder the service user can write (the agent makes it writable for the unit). If the dump fails the job fails and the last good dump stays.

Immich's restore page reads the Immich and PostgreSQL versions from the dump's file name (`immich-db-backup-20261208T003000-v3.4.1-pg14.19.sql.gz`), which a fixed or date-only `output` name cannot give. So the script writes the file itself, into the hook's `dir`:

```yaml
pre_backup:
  - command: ["/opt/jabs-sync-agent/hooks/immich-db-dump.sh", "immich_postgres"]
    dir: /mnt/nas1/immich/db-dump
post_backup:
  - command: ["/opt/jabs-sync-agent/hooks/prune-old-files.sh", "immich-db-backup-*.sql.gz", "14"]
    dir: /mnt/nas1/immich/db-dump
    on_failure: ignore
```

The dump script asks Immich (`http://localhost:2283`, or a third argument) for its version. Every run adds a file; [hooks/prune-old-files.sh](../hooks/prune-old-files.sh) keeps the newest N (pattern and count as arguments, `dir` as the folder), looks only at matching files directly in that folder, orders them by modification time, and deletes nothing unless the job succeeded. Both scripts also accept the folder as an argument.

## Privileges and the hardened service

The service and the run unit are hardened (see [Installing](install.md)): `NoNewPrivileges` means **`sudo` does not work inside a command**, and `ProtectSystem=strict` means a command can write only to the folders listed by `python -m app paths` (the agent's `data/`, each pair's destination and `backup_dir`). The folder of every `output`, every `dir` and every `writable` entry is added to that list, so run `sudo deploy/install.sh` after adding or changing one. That also rules out `mount` and `umount` (setuid programs): use a systemd automount unit instead, and put anything else that must run as root in a separate root-owned unit.
