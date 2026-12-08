import threading
import time

import pytest

from app import config, ops, runner
from app.config import Config, ConfigError, Hook
from app.rsync import StopRequest

from .conftest import jid, requires_rsync, write_config, write_job
from .test_runner import Recorder, env, files, make_job, put  # noqa: F401 (env is a fixture)


def hook_yaml(section: str, script: str, extra: str = "") -> str:
    return f"{section}:\n  - command: [/bin/sh, -c, '{script}']\n{extra}"


class TestConfig:
    def test_a_job_file_loads_its_hooks(self, home):
        write_config(home)
        path = write_job(home, "m", """
pairs:
  - {source: /a, destination: /b}
pre_backup:
  - command: ["/bin/true", "x"]
post_backup:
  - command: ["/usr/local/bin/done.sh"]
    output: /var/lib/jabs/done.txt
    on_failure: ignore
    timeout: 60
""")
        job = config.load_job(path, config.load_config())
        assert job.pre_backup == [Hook(command=["/bin/true", "x"])]
        assert job.post_backup[0].on_failure == "ignore" and job.post_backup[0].timeout == 60

    def test_an_invalid_hook_names_the_key(self, home):
        write_config(home)
        path = write_job(home, "m", "pairs:\n  - {source: /a, destination: /b}\npre_backup:\n  - command: [./x.sh]\n")
        with pytest.raises(ConfigError, match=r"pre_backup\.0\.command"):
            config.load_job(path, config.load_config())

    def test_hook_output_folders_are_writable_paths(self, home):
        write_config(home)
        write_job(home, "m", "pairs:\n  - {source: /a, destination: /b}\n"
                             "pre_backup:\n  - command: [/bin/true]\n    output: /var/lib/jabs/sysinfo/a.txt\n")
        assert "/var/lib/jabs/sysinfo" in ops.writable_paths(config.load_config())


    def test_hook_writable_folders_are_writable_paths(self, home):
        write_config(home)
        write_job(home, "m", "pairs:\n  - {source: /a, destination: /b}\n"
                             "pre_backup:\n  - command: [/bin/true]\n    writable: [/var/lib/jabs/dumps/]\n")
        assert "/var/lib/jabs/dumps" in ops.writable_paths(config.load_config())


    def test_hook_dir_is_a_writable_path(self, home):
        write_config(home)
        write_job(home, "m", "pairs:\n  - {source: /a, destination: /b}\n"
                             "pre_backup:\n  - command: [/bin/true]\n    dir: /var/lib/jabs/work/\n")
        assert "/var/lib/jabs/work" in ops.writable_paths(config.load_config())


class TestRunner:
    def test_a_failing_pre_command_fails_every_pair_and_copies_nothing(self, home, tmp_path, env):
        job = make_job(home, tmp_path, pairs=("one", "two"),
                       extra=hook_yaml("pre_backup", "echo not mounted >&2; exit 1"))
        put(tmp_path / "one" / "src", {"a.txt": "a"})
        client = Recorder()
        assert runner.run_job(job, Config(), client) is False
        assert not (tmp_path / "one" / "dst").exists()
        completes = client.all("send_sync_complete")
        assert [c[1][2] for c in completes] == ["one", "two"]
        assert all(c[2]["success"] is False and "not mounted" in c[2]["error_message"] for c in completes)
        assert len({c[2]["job_run_id"] for c in completes}) == 1
        assert [n[0] for n in env["notices"]] == ["error"] and env["pings"][0][0] == "down"

    def test_post_runs_after_a_failed_job_and_sees_the_result(self, home, tmp_path, env):
        out = tmp_path / "result"
        job = make_job(home, tmp_path, extra=hook_yaml("pre_backup", "exit 1") +
                       hook_yaml("post_backup", f"echo $JABS_RESULT > {out}"))
        assert runner.run_job(job, Config(), Recorder()) is False
        assert out.read_text().strip() == "failed"

    def test_a_stop_during_a_pre_command_is_not_a_failure(self, home, tmp_path, env):
        job = make_job(home, tmp_path, extra=hook_yaml("pre_backup", "sleep 30"))
        stop = StopRequest()
        threading.Timer(1.0, stop.request).start()
        client = Recorder()
        started = time.monotonic()
        assert runner.run_job(job, Config(), client, stop=stop) is True
        assert time.monotonic() - started < 15
        assert client.first("send_sync_complete")[2]["stopped"] is True and env["notices"] == []

    @requires_rsync
    def test_hooks_surround_the_sync_and_a_post_failure_changes_nothing(self, home, tmp_path, env):
        order = tmp_path / "order"
        job = make_job(home, tmp_path, extra=hook_yaml("pre_backup", f"echo pre >> {order}") +
                       hook_yaml("post_backup", f"echo post >> {order}; exit 5"))
        put(tmp_path / "media" / "src", {"a.txt": "a"})
        assert runner.run_job(job, Config(), Recorder()) is True
        assert order.read_text().split() == ["pre", "post"]
        assert files(tmp_path / "media" / "dst") == {"a.txt": "a"}
        assert [n[0] for n in env["notices"]] == ["backup_complete", "error"] and env["pings"][0][0] == "up"

    def test_dry_run_skips_hooks(self, home, tmp_path, env):
        marker = tmp_path / "ran"
        job = make_job(home, tmp_path, extra=hook_yaml("pre_backup", f"touch {marker}"))
        put(tmp_path / "media" / "src", {"a.txt": "a"})
        runner.run_job(job, Config(), Recorder(), dry_run=True)
        assert not marker.exists()


class TestOutputName:
    def test_date_codes_in_the_file_name_are_expanded(self, tmp_path):
        import logging
        from app import hooks
        hook = Hook(command=["/bin/echo", "dump"], output=str(tmp_path / "db-%Y-%m-%d.sql"))
        assert hooks.run_hooks([hook], "pre", {}, logging.getLogger("t")) is None
        assert [p.name for p in tmp_path.iterdir()] == [time.strftime("db-%Y-%m-%d.sql")]

    def test_date_codes_in_the_folder_are_rejected(self):
        with pytest.raises(ValueError):
            Hook(command=["/bin/true"], output="/var/%Y/db.sql")

    def test_dir_is_created_and_passed_to_the_command(self, tmp_path):
        import logging
        from app import hooks
        folder = tmp_path / "work"
        hook = Hook(command=["/bin/sh", "-c", 'echo "$JABS_HOOK_DIR" > "$JABS_HOOK_DIR/seen"'], dir=str(folder))
        assert hooks.run_hooks([hook], "pre", {}, logging.getLogger("t")) is None
        assert (folder / "seen").read_text().strip() == str(folder)
