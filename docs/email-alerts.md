# Email alerts

Set `email.smtp_server` and `email.to_addrs` in `config.yaml` and the login in `.env`, then send a test with `jabs-sync-agent testmail`. By default a failed pair and a verify mismatch send a message (`notify_on.error`); `notify_on.backup_complete` adds one per finished pair. A stop sends nothing.
