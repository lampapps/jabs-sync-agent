# Logs and troubleshooting

The agent logs to stderr, which systemd captures in the journal. It writes no log files.

```bash
journalctl -u jabs-sync-agent -f                  # follow live
journalctl -u jabs-sync-agent -p warning          # warnings and errors only
```

Set `ENV_MODE=development` in `.env` for DEBUG level. Use the unit name you gave `--name` if it is not `jabs-sync-agent`.

| Symptom | Likely cause |
| --- | --- |
| `could not start: Could not acquire lock` | Another run of the same job is still going (a manual `run` or the previous tick) |
| `Source directory not accessible` | A mount dropped, or the path in the job is wrong |
| `permission denied` on other users' files from a run started in a shell | Only the service and the run unit have `--read-all`. Run it from the admin console, or `sudo systemctl start jabs-sync-agent-run@JOB_ID.run` (`.dry` for a dry run) and read it with `journalctl -u 'jabs-sync-agent-run@*' -f` |
| `Destination has only N GiB free` | `min_free_bytes` is set and the destination is nearly full |
| `Source is empty and delete is on` | The source mount is missing (or really empty: set `refuse_empty_source: false`) |
| `could not connect to the rsync daemon` | Wrong host or port, the daemon is not running, or Tailscale is down on this machine; try `remotes` |
| `check the module name, user and password` | The module, `user` or the content of the remote's password file is wrong |
| `Password file for remote ... not found` | The remote's password file is missing: run `secrets`, or press `c` on the Files tab |
| `Password file for remote ... is empty` | `secrets/NAME.secret` has no password yet: select it on the Files tab and press `e` |
| `Password file for remote ... is readable by other users` | `chmod 600` the file (rsync refuses it otherwise); editing it in the console does this |
| `would delete more files than max_delete allows` | A mass deletion was blocked; check that the source is complete, then raise `max_delete` or run once without it |
| `Sync completed with warnings (partial transfer)` | rsync hit vanished or unreadable files mid-run (exit 23 or 24) |
| `rsync binary not found` | Install rsync, or set `RSYNC_BIN` in `.env` |
| Quick verify keeps finding mismatches | Something else writes to the destination, or `delete` differs from the sync |
| The service cannot write to a new destination | Run `sudo deploy/install.sh` again so the sandbox allows it |
| `update` says tracked files have local changes | Revert or commit your edits to files in the clone (`git status`); `config/`, `.env` and `secrets/` are not tracked |
