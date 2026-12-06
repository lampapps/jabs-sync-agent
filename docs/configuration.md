# Configuration

`config/config.yaml` (from `config/config.example.yaml`) holds the settings shared by all jobs. A job file in `config/jobs/*.yaml` lists its source and destination pairs and can override `verify_after_sync`, `use_common_exclude` and any rsync option. `config/config.example.yaml` documents every global key, and `config/templates/full.yaml` lists every job setting with comments. Patterns every job skips live in `config/common_exclude.yaml` (from `config/common_exclude.example.yaml`). Secrets live only in `.env`: `JABS_SMTP_USERNAME` and `JABS_SMTP_PASSWORD`, `JABS_DASHBOARD_URL`, `JABS_AGENT_KEY`, `UPTIME_KUMA_URL`, `RSYNC_BIN`, `ENV_MODE`; and a remote's password in its file under `secrets/` (see [Remotes](remotes.md)).

Blank values in YAML (`backup_dir:`) mean "use the default". Check the files with `jabs-sync-agent config`; the [admin console](admin-console.md) edits and validates every file.

## Job templates

A new install has no job files. `config/templates/` holds the starting points:

| Template | Contents |
| --- | --- |
| `minimal.yaml` | Only what a job needs: its id and name, one pair and one (disabled) schedule |
| `full.yaml` | Every setting a job can have, each explained and commented out |
| `immich.yaml` | Mirror an Immich library after dumping its database, see [hooks](hooks.md) |

In the admin console press `n` on the Jobs tab and choose a template; the console copies it to `config/jobs/NAME.yaml`, sets the name, gives the job its id and opens it in the editor. `jabs-sync-agent job new NAME` does the same with `full`. From a shell, copy the file yourself, set `job_name`, and give the copy its id:

```bash
cd /opt/jabs-sync-agent
cp config/templates/minimal.yaml config/jobs/photos.yaml
nano config/jobs/photos.yaml                 # job_name, the pair's paths, enable the schedule
jabs-sync-agent job adopt                    # replaces the placeholder job_id
```

A file in `config/templates/` is a template when it ends in `.yaml`; its description in the picker is the `# Template: ...` line near the top. It must keep the placeholder `job_id` and `job_name: "example"` and have every schedule disabled.

## Job identity

Every job file has a `job_id` (a UUID that `job new` and the console's New job write). It identifies the job on the dashboard and in the agent's state and lock file; the file name and `job_name` are only labels, so you can rename both without losing history. Never edit or copy a `job_id`: a copied file needs its own (delete the line and run `job adopt`). The agent refuses a job file without a valid, unique id and says how to fix it. A pair is identified by its `name` within the job (by default the source's last path component), so give each pair an explicit `name` and do not rename it afterwards: a renamed pair starts a new history on the dashboard.
