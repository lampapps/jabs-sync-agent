# Installing the sync agent

The agent is installed from its git repository and always sits at a release tag (`vMAJOR.MINOR.PATCH`), which is what [updating](updating.md) follows. Several JABS agents can share a machine: each one has its own directory, virtual environment, units and command, all named after it, and they share only the `jabs` account.

## Quick install

On a Debian or Ubuntu host (any systemd Linux works; the script only installs packages with `apt`), download the script, read it, and run it as root:

```bash
curl -fsSLO https://raw.githubusercontent.com/lampapps/sync_agent/main/deploy/bootstrap.sh
less bootstrap.sh
sudo bash bootstrap.sh
```

It asks before it installs anything. It:

1. installs the missing prerequisites (`git`, `python3-venv`, `rsync`) with `apt-get`, after a confirmation. It uses the first Python 3.11 or newer it finds (`python3`, then `python3.14` down to `python3.11`), so a newer interpreter that is installed but not the default is fine; the venv package is then the matching one (`python3.11-venv`);
2. creates the system account `jabs` (home directory, bash shell) if it does not exist, adds it to `systemd-journal` and `sudo`, and asks you to set its password, which the console needs when it uses `sudo`;
3. clones the newest release into `/opt/jabs-sync-agent`, owned by `jabs`;
4. runs `./setup.sh` as `jabs` (virtual environment, dependencies, example config files, the `secrets/` directory for remotes' passwords);
5. installs the command `/usr/local/bin/jabs-sync-agent`.

It does not start any sync and does not install the timer unless you add `--install-units`. Running it again is safe: an existing clone is left alone (use [`update`](updating.md)).

| Option | Meaning |
| --- | --- |
| `--user NAME` | Account to create and run as (default `jabs`) |
| `--dir DIR` | Install directory (default `/opt/jabs-sync-agent`) |
| `--name NAME` | Name of the command and the units (default `jabs-sync-agent`); use it with `--dir` for a second install |
| `--ref TAG` | Install this tag or branch instead of the newest release |
| `--yes` | Do not ask before installing packages |
| `--python CMD` | Create the virtual environment with this interpreter (a name on `PATH` or a path) instead of the one found automatically |
| `--no-deps` | Do not check or install prerequisites |
| `--no-password` | Do not run `passwd` for the account |
| `--no-sudo-group` | Do not add the account to the `sudo` group (the console then cannot start run units or change units) |
| `--install-units [--read-all]` | Also run `deploy/install.sh` (see [below](#what-deployinstallsh-does)) |
| `--dry-run` | Print every step and change nothing |

Then configure it. Run the command from any administrator account; it re-runs itself as `jabs` through `sudo`:

```bash
jabs-sync-agent
```

With arguments it runs a command instead of the console: `jabs-sync-agent jobs`, `jabs-sync-agent update --check`.

## Configure and start

The [admin console](admin-console.md) page lists every tab.

1. **Configure** (tab `3` Files). Select `.env` and press `e` to edit it in your system editor: set the dashboard URL and key and the SMTP login if you want them (`JABS_DASHBOARD_URL`, `JABS_AGENT_KEY`, `JABS_SMTP_USERNAME`, `JABS_SMTP_PASSWORD`). Do the same for `config.yaml` (rsync defaults, email, [remotes](remotes.md)). The files document themselves, so leave what you do not need. The console checks each file when you close the editor and offers to revert a mistake. When you add a remote, it offers to create the remote's password file and open it for the password.

2. **Add your jobs** (tab `1` Jobs). A new install has no jobs. Press `n`, choose a template (`minimal` has only a name, one pair and a schedule; `full` lists every setting with comments), give the job a name, and the new file opens in the editor with its own job id. Point each pair at real directories and enable a schedule. Job files from before 0.10.0 have no id: press `i` (or run `jabs-sync-agent job adopt`) once to give them one.

3. **Test email** (tab `4` Diagnostics): press `m` to send a test message. With a dashboard configured, `h` sends one heartbeat to test the link.

4. **Try a job** (tab `1` Jobs): select it and press `d` for a dry run. rsync's output streams in a window and nothing is changed.

5. **Install the timer** (tab `5` Service): press `i`, choose the user and whether to allow reading other users' files, and give your password to `sudo`. Or, from a terminal:

   ```bash
   sudo /opt/jabs-sync-agent/deploy/install.sh --read-all
   ```

6. **Check it.** Tab `5` Service shows the service and timer and the journal of the selected one (`/` filters it, `f` pauses it); tab `4` Diagnostics `t` runs a tick now.

Every step can also be done on the command line (`jabs-sync-agent config`, `run JOB --dry-run`; see [Commands](usage.md#commands)).

## Manual install

The same without the script, as the user that will own the install:

```bash
git clone --branch vX.Y.Z https://github.com/lampapps/sync_agent.git /opt/jabs-sync-agent   # a release tag from the Tags page
cd /opt/jabs-sync-agent
./setup.sh
sudo deploy/install.sh --wrapper-only     # the jabs-sync-agent command
```

`setup.sh` creates the virtual environment, installs the dependencies, copies the example `config/config.yaml`, `config/common_exclude.yaml` and `.env` (never overwriting existing files), and creates the `secrets/` directory (and an empty password file for each remote already in `config.yaml`). It creates no job; see [Job templates](configuration.md#job-templates). It refuses to run as root, because root-owned files would stop the service from writing its own data. If `python3` is older than 3.11, choose another interpreter: `PYTHON=python3.11 ./setup.sh` (needs `python3.11-venv`); `bootstrap.sh` does this for you. Once `.venv` exists its interpreter is kept, so [updates](updating.md) do not need `PYTHON`.

## What `deploy/install.sh` does

It installs a oneshot service and a timer (`jabs-sync-agent.service` and `.timer`), plus a template unit (`jabs-sync-agent-run@.service`) that runs one job on demand, runs the config check as the service user, starts the timer, and installs the `jabs-sync-agent` command in `/usr/local/bin`. The service is hardened (`ProtectSystem=strict`, `NoNewPrivileges`, private `/tmp`) and may write only to `data/`, each pair's destination and each `backup_dir`, which it reads from your config with `python -m app paths`. **Run the script again after adding a destination or a `backup_dir`.** Running it again keeps the user and `--read-all` of the installed units unless you pass new ones, so it is safe to run without options.

The command is a small root-owned script that opens the admin console, or runs `python -m app ARGS`, always as the install's owner (through `sudo -u` when you are someone else). The script never overwrites a file of that name that does not belong to this install.

| Option | Meaning |
| --- | --- |
| `--user NAME` | Run as this user (default: the installed units' user, else the owner of the install directory). `root` is allowed, with a warning. |
| `--read-all` | Let a non-root user read files it does not own (`CAP_DAC_READ_SEARCH`), to sync system directories or other users' homes. |
| `--no-read-all` | Remove `--read-all` from units installed with it. |
| `--name UNIT` | Unit and command name (default `jabs-sync-agent`). |
| `--no-start` | Install and enable the timer without starting it. |
| `--bin-dir DIR` | Where the command goes (default `/usr/local/bin`). |
| `--no-wrapper` | Do not install the command. |
| `--wrapper-only` | Install only the command (the bootstrap script does this before the config exists). |
| `--render-only DIR` | Write the unit files and the command into DIR and change nothing on the system. |

```bash
systemctl status jabs-sync-agent.timer
journalctl -u jabs-sync-agent -f          # logs
sudo systemctl start jabs-sync-agent      # run a tick now
```

## Running as a dedicated user

The quick install already does this: everything is installed and run by one account, `jabs`. To sync other users' home directories, give the service `--read-all`:

```bash
sudo /opt/jabs-sync-agent/deploy/install.sh --read-all
```

The read access is a capability that systemd gives the service (and the run unit), not a permission of the account. A job started by hand from a shell (`python -m app run JOB`) runs with only that account's own permissions and will report "permission denied" for other users' files. The admin console avoids this: when the run unit is installed it starts the job as a service through `sudo systemctl`, which asks for the password of the account running the console (`sudo` group membership is needed). Membership of `systemd-journal` lets the console show the run's output. `--read-all` is read access only: writing into another user's files, or keeping owners (`preserve_owner`), needs `--user root`.
