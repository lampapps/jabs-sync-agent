# Security

No encryption or authentication is used for a local or NFS-mounted transfer: those paths are on a trusted LAN. The rsync daemon protocol to a remote is authenticated by a password but **not encrypted**, so use it only over a network that already is, such as Tailscale (WireGuard).

- **Remote passwords** are read from `chmod 600` files in the `chmod 700` `secrets/` directory (see [Remotes](remotes.md)), never from a command line or a log. The agent checks the mode before it starts rsync, and the console keeps a file it creates or edits at `600`.
- **Other secrets** (the dashboard key and the SMTP login) are kept in `.env`, which `setup.sh` makes owner-only. `.env`, `secrets/` and every `*.secret` file are git ignored.
- **The service** runs as an unprivileged user in a read-only sandbox that can write only the directories listed by `python -m app paths`.
- **Updates** come from git tags of the project's repository and are installed only when you ask; see [Updating](updating.md).
