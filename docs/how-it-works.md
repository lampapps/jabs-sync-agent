# How it works

- **A job is a list of pairs.** Each pair mirrors one source into one destination with `rsync` and is reported to the dashboard as its own target (shown as `job_name:pair name`, identified by the pair's name within the job). A failing pair never stops the pairs after it.
- **Defaults suit a LAN or NFS mount:** whole-file copies between local paths, no ownership, a 300 second idle timeout, resumable partial files (`--partial-dir`), and `--delete` so the destination is an exact mirror. Set `delete: false` for an append-only copy.
- **Safety:** a source and a destination may not contain each other, a missing or unreadable source fails the pair before rsync starts, and `min_free_bytes` refuses to sync into a nearly full destination. With `delete` on, a source with no files at all fails the pair (`refuse_empty_source`), because a dropped NFS mount looks exactly like an empty folder and would wipe the destination; and `max_delete` fails a pair rather than let one run delete more than that many files.
- **Stopping is not an error.** `stop JOB`, `SIGTERM` and `Ctrl-C` end the running rsync gracefully. rsync keeps its partial file, the dashboard shows the run as `stopped`, no alert is sent, and the next run carries on. Pairs that had not started are finalized as stopped.
- **No database.** The agent keeps a lock file per job and a small `data/state.json` (which schedule slots were served and each job's last result), both keyed by job id.
- **Scheduled by a systemd timer.** It starts a short-lived service every 5 minutes that runs `python -m app tick`; see [Scheduling](usage.md#scheduling).
- **Installed at a release tag.** The clone sits on a detached HEAD at a `vMAJOR.MINOR.PATCH` tag and only [`update`](updating.md) moves it.
- Exit codes 23 and 24 from rsync (some files skipped or vanished) are a warning, not a failure.
