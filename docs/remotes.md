# Remotes

A pair's `source` or `destination` is an absolute local directory, or `name:path` for a remote declared under `remotes:` in `config.yaml`. A remote is an [rsync daemon](https://rsync.samba.org/ftp/rsync/rsyncd.conf.html) module, such as the one a NAS exposes. One side of a pair must be local, because rsync cannot copy between two remotes.

```yaml
remotes:
  nas2:
    host: "nas2.tailnet.ts.net"        # Tailscale name or IP
    module: "backup"                   # [backup] in the daemon's rsyncd.conf
    user: "jabs"
    port: 873
```

## The password file

A remote with a `user` reads its password from `secrets/NAME.secret` in the install directory (here `secrets/nas2.secret`). The file holds only the module password, on one line. It must be readable by the agent's user alone (`chmod 600`), because rsync refuses a file others can read; the `secrets/` directory is `chmod 700`. The password never appears on a command line, in a log or in YAML, and `secrets/` is not tracked by git.

You do not create the file by hand:

- **Console:** after you save a `config.yaml` that adds a remote, the Files tab offers to create the empty file and open it. The Files tab also lists each remote's file with its state (missing, empty, readable by others, OK), `e` edits it, and `c` creates the missing ones.
- **Command line:** `jabs-sync-agent secrets` creates the directory and an empty file for every remote that lacks one, then lists which still need a password. `setup.sh` runs it, so `update` does too.

A sync to or from a remote fails before rsync starts, with a message saying why, when the file is missing, empty or readable by others. `remotes` (tab `4` Diagnostics, `n`) reports the same without connecting.

To keep the file elsewhere, set `password_file` to an absolute path in the remote's entry; that file is yours and is never created or changed by the agent. A remote without a `user` needs no password file.

On the NAS, add the user to the module's `auth users` and `secrets file` (`jabs:PASSWORD`, also `chmod 600`). Check the connection with `jabs-sync-agent remotes`; with Tailscale installed it also says whether the connection is direct or relayed, since a relayed one is far slower.

## Transfers with a remote

With a remote involved, delta transfer is used instead of whole-file copies (`whole_file` left blank decides), `contimeout` bounds the wait for the daemon, and `bwlimit` (KiB/s) and `compress` are there if the link needs them. `backup_dir` is not available for a remote destination, because rsync resolves it on the NAS.

A job that mirrors in both directions is one job with two ordered pairs; they run in the order listed:

```yaml
job_id: "3b1f6c2e-8a54-4d0e-9a41-5f7c2d9b6e10"   # written by `job new`; never edit or copy it
job_name: "nas-sync"
stop_at: "07:00"
pairs:
  - name: "dirA"
    source: "/mnt/nas1/dirA"
    destination: "nas2:dirA"
  - name: "dirB"
    source: "nas2:dirB"
    destination: "/mnt/nas1/dirB"
schedules:
  - cron: "0 19 * * *"
    enabled: true
```

The config check rejects a pair that writes where another pair reads or writes, because with `delete` on that loop would remove data.
