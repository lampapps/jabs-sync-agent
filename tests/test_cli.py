import os
import pwd
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import __main__ as cli
from app import ops, runner, state
from app.config import ConfigError

from .conftest import REPO_ROOT, requires_rsync, write_config, write_job, jid
from .test_runner import put

JOB = ('job_name: "{name}"\npairs:\n  - source: {src}\n    destination: {dst}\n'
       'schedules:\n  - cron: "{cron}"\n    enabled: true\n')


def run(*argv):
    return cli.main(list(argv))


@pytest.fixture
def media(home, tmp_path):
    write_config(home, "use_common_exclude: false\n")
    write_job(home, "media", JOB.format(name="media", src=tmp_path / "src", dst=tmp_path / "dst", cron="0 2 * * *"))
    write_job(home, "manual", f'pairs:\n  - source: {tmp_path / "m_src"}\n    destination: {tmp_path / "m_dst"}\n')
    return tmp_path


class TestConfigAndJobs:
    def test_config_lists_jobs_pairs_and_schedules(self, media, capsys):
        assert run("config") == 0
        out = capsys.readouterr().out
        assert "OK" in out and "standalone" in out and f"media ({jid('media')}): 1 pair(s), 0 2 * * *" in out
        assert f"manual ({jid('manual')}): 1 pair(s), no schedule enabled" in out

    def test_config_fails_on_a_broken_job_and_says_which(self, media, home, capsys):
        write_job(home, "bad", "pairs: []\n")
        assert run("config") == 1
        assert "bad.yaml" in capsys.readouterr().err

    def test_a_missing_config_is_a_clean_error(self, home, capsys):
        assert run("config") == 1
        assert "config.example.yaml" in capsys.readouterr().err

    def test_jobs_shows_next_and_last_run(self, media, capsys):
        state.record_run(jid("media"), {"success": True, "finished_at": 1_800_000_000})
        state.record_run(jid("manual"), {"success": True, "stopped": True, "finished_at": 1_800_000_000})
        assert run("jobs") == 0
        lines = {line.split("\t")[0]: line for line in capsys.readouterr().out.splitlines()}
        assert "next 20" in lines["media"] and "last ok" in lines["media"]
        assert "next -" in lines["manual"] and "last stopped" in lines["manual"]


@requires_rsync
class TestRunAndVerify:
    def test_run_mirrors_and_exits_zero(self, media):
        put(media / "src", {"a.txt": "a"})
        assert run("run", "media") == 0
        assert (media / "dst" / "a.txt").read_text() == "a"

    def test_run_exits_nonzero_when_a_pair_fails(self, media):
        assert run("run", "media") == 1

    def test_a_dry_run_changes_nothing(self, media):
        put(media / "src", {"a.txt": "a"})
        assert run("run", "media", "--dry-run") == 0
        assert not (media / "dst").exists()

    def test_run_unit_runs_the_job_named_in_the_instance(self, media):
        put(media / "src", {"a.txt": "a"})
        assert run("run-unit", f"{jid('media')}.dry") == 0
        assert not (media / "dst").exists()
        assert run("run-unit", f"{jid('media')}.run") == 0
        assert (media / "dst" / "a.txt").read_text() == "a"

    def test_run_unit_refuses_a_malformed_instance(self, media, capsys):
        assert run("run-unit", "media.run") == 2
        assert "not a run unit instance name" in capsys.readouterr().err
        assert not (media / "dst").exists()

    def test_an_unknown_job_is_a_clean_error(self, media, capsys):
        assert run("run", "nope") == 1
        assert "not found" in capsys.readouterr().err

    def test_verify_reports_ok_mismatch_and_skipped(self, media, capsys):
        put(media / "src", {"a.txt": "a"})
        run("run", "media")
        capsys.readouterr()
        assert run("verify", "media") == 0
        assert "OK" in capsys.readouterr().out
        put(media / "src", {"new.txt": "n"})
        assert run("verify", "media") == 1
        assert "MISMATCH" in capsys.readouterr().out
        assert run("verify") == 1
        out = capsys.readouterr().out
        assert "SKIPPED" in out and "manual:" in out  # the manual job's folders do not exist

    def test_a_deep_verify_is_labelled(self, media, capsys):
        put(media / "src", {"a.txt": "a"})
        run("run", "media")
        capsys.readouterr()
        assert run("verify", "media", "--deep") == 0
        assert "deep" in capsys.readouterr().out


class TestInstallScript:
    @pytest.fixture
    def render(self, tmp_path):
        root = tmp_path / "agent"
        (root / "config" / "jobs").mkdir(parents=True)
        shutil.copytree(REPO_ROOT / "deploy", root / "deploy")
        (root / "app").symlink_to(REPO_ROOT / "app")
        (root / ".venv").symlink_to(Path(sys.prefix))  # python finds its site-packages through pyvenv.cfg
        (root / "config" / "config.yaml").write_text("")

        def run_install(*args, env=None):
            out = root / "out"
            result = subprocess.run(
                [str(root / "deploy" / "install.sh"), *args, "--render-only", str(out)], capture_output=True, text=True,
                env={**os.environ, "HOME": str(root), "JABS_UNIT_DIR": str(root / "no-units"), **(env or {})}, check=False)
            return result, out

        run_install.root = root
        return run_install

    def installed_unit(self, render, text):
        units = render.root / "installed-units"
        units.mkdir()
        (units / "jabs-sync-agent.service").write_text(text)
        return {"JABS_UNIT_DIR": str(units)}

    def test_the_default_user_is_the_owner_of_the_install(self, render):
        if os.geteuid() == 0:
            pytest.skip("the owner would be root")
        result, out = render()
        assert result.returncode == 0, result.stderr
        assert f"User={pwd.getpwuid(os.getuid()).pw_name}" in (out / "jabs-sync-agent.service").read_text()

    def test_a_rerun_keeps_the_installed_user_and_read_all(self, render):
        env = self.installed_unit(render, "[Service]\nUser=svc\nAmbientCapabilities=CAP_DAC_READ_SEARCH\n")
        result, out = render(env=env)
        service = (out / "jabs-sync-agent.service").read_text()
        assert result.returncode == 0, result.stderr
        assert "User=svc" in service and "AmbientCapabilities=CAP_DAC_READ_SEARCH" in service
        assert "Keeping user svc" in result.stdout and "Keeping --read-all" in result.stdout

    def test_flags_override_what_was_installed(self, render):
        env = self.installed_unit(render, "[Service]\nUser=svc\nAmbientCapabilities=CAP_DAC_READ_SEARCH\n")
        result, out = render("--user", "other", "--no-read-all", env=env)
        service = (out / "jabs-sync-agent.service").read_text()
        assert "User=other" in service and "CAP_DAC_READ_SEARCH" not in service

    def test_the_command_is_rendered_for_this_install(self, render):
        result, out = render("--user", "jim", "--name", "sync-test")
        assert result.returncode == 0, result.stderr
        command = (out / "sync-test.command").read_text()
        assert f"# JABS wrapper for {render.root} (" in command and f'APP_DIR="{render.root}"' in command
        assert not any(token in command for token in ("@APP_DIR@", "@OWNER@", "@NAME@"))
        assert subprocess.run(["sh", "-n", str(out / "sync-test.command")], check=False).returncode == 0

    def test_the_command_runs_the_app_as_the_owner(self, render):
        if os.geteuid() == 0:
            pytest.skip("root would need a second account")
        result, out = render("--user", "jim")
        assert result.returncode == 0, result.stderr
        (render.root / ".venv").unlink()
        (render.root / ".venv" / "bin").mkdir(parents=True)
        fake = render.root / ".venv" / "bin" / "python"
        fake.write_text('#!/bin/sh\necho "cwd=$PWD args=$*"\n')
        fake.chmod(0o755)
        command = out / "jabs-sync-agent.command"
        command.chmod(0o755)
        plain = subprocess.run([str(command)], capture_output=True, text=True, check=False)
        with_args = subprocess.run([str(command), "update", "--check"], capture_output=True, text=True, check=False)
        assert plain.stdout.strip() == f"cwd={render.root} args=-m app admin"
        assert with_args.stdout.strip() == f"cwd={render.root} args=-m app update --check"

    def test_wrapper_only_needs_root_and_excludes_no_wrapper(self, render):
        script = str(render.root / "deploy" / "install.sh")
        result = subprocess.run([script, "--wrapper-only", "--no-wrapper"], capture_output=True, text=True, check=False)
        assert result.returncode != 0 and "contradict" in result.stderr
        if os.geteuid() != 0:
            result = subprocess.run([script, "--wrapper-only"], capture_output=True, text=True, check=False)
            assert result.returncode != 0 and "run with sudo" in result.stderr

    def test_the_run_unit_is_a_template_that_runs_one_job(self, render):
        result, out = render("--user", "jim", "--name", "sync-test")
        assert result.returncode == 0, result.stderr
        run_unit = (out / "sync-test-run@.service").read_text()
        assert f"ExecStart={render.root}/.venv/bin/python -m app run-unit %i" in run_unit
        assert "User=jim" in run_unit and "Type=oneshot" in run_unit and "KillSignal=SIGINT" in run_unit
        assert "ProtectSystem=strict" in run_unit and "NoNewPrivileges=yes" in run_unit
        assert "@NAME@" not in run_unit and "@USER@" not in run_unit and "@CAPS@" not in run_unit
        assert "CAP_DAC_READ_SEARCH" not in run_unit

    def test_read_all_gives_the_run_unit_the_capability_too(self, render):
        result, out = render("--user", "jim", "--read-all")
        for name in ("jabs-sync-agent.service", "jabs-sync-agent-run@.service"):
            text = (out / name).read_text()
            assert "AmbientCapabilities=CAP_DAC_READ_SEARCH" in text and "CapabilityBoundingSet=CAP_DAC_READ_SEARCH" in text


class TestOtherCommands:
    def test_stop_says_when_nothing_is_running(self, media, capsys):
        assert run("stop", "media") == 1
        assert "not running" in capsys.readouterr().err

    def test_paths_lists_the_data_dir_and_destinations(self, media, capsys, home):
        assert run("paths") == 0
        listed = capsys.readouterr().out.split()
        assert str(home / "data") in listed and str(media / "dst") in listed

    def test_reset_needs_confirmation(self, media, capsys):
        state.record_run(jid("media"), {"success": True, "finished_at": 1})
        assert run("reset") == 2
        assert state.read()
        assert run("reset", "--yes") == 0
        assert state.read() == {}

    def test_testmail_needs_email_settings(self, media, capsys):
        assert run("testmail") == 1
        assert "not configured" in capsys.readouterr().err

    def test_testmail_sends_with_the_configured_server(self, media, home, monkeypatch):
        write_config(home, "email:\n  smtp_server: smtp.example.com\n  to_addrs: [a@example.com]\n")
        sent = []
        monkeypatch.setattr(cli.mailer, "send", lambda email, subject, body: sent.append(subject) or True)
        assert run("testmail") == 0 and sent == ["JABS sync agent test message"]


class TestJobCommands:
    def test_job_new_creates_a_file_with_its_own_id(self, home, capsys):
        write_config(home)
        (home / "config" / "templates").mkdir()
        (home / "config" / "templates" / "full.yaml").write_text(
            'job_id: "00000000-0000-4000-8000-000000000000"\njob_name: "example"\n'
            'pairs:\n  - source: /p\n    destination: /q\n')
        assert run("job", "new", "photos") == 0
        assert "photos.yaml" in capsys.readouterr().out
        assert run("job", "new", "photos") == 1 and "already exists" in capsys.readouterr().err
        assert run("job", "new", "bad name") == 1
        assert run("config") == 0

    def test_job_adopt_gives_ids_and_config_then_passes(self, home, capsys):
        write_config(home)
        (home / "config" / "jobs" / "old.yaml").write_text("pairs:\n  - source: /p\n    destination: /q\n")
        assert run("config") == 1 and "job adopt" in capsys.readouterr().err
        assert run("job", "adopt") == 0
        assert "old.yaml: job_id" in capsys.readouterr().out
        assert run("config") == 0
        assert run("job", "adopt") == 0 and "already has a job_id" in capsys.readouterr().out

    def test_job_adopt_can_name_files(self, home, capsys):
        write_config(home)
        one = home / "config" / "jobs" / "one.yaml"
        two = home / "config" / "jobs" / "two.yaml"
        for path in (one, two):
            path.write_text("pairs:\n  - source: /p\n    destination: /q\n")
        assert run("job", "adopt", str(one)) == 0
        assert "job_id" in one.read_text() and "job_id" not in two.read_text()

    def test_job_without_a_subcommand_prints_usage(self, home, capsys):
        write_config(home)
        assert run("job") == 2 and "usage" in capsys.readouterr().err


class TestOps:
    def test_format_last(self):
        assert ops.format_last(None) == "-"
        assert ops.format_last({"success": False, "finished_at": 0}).startswith("FAILED")
        assert ops.format_last({"success": True, "stopped": True, "finished_at": 0}).startswith("stopped")

    def test_writable_paths_include_backup_dirs(self, home, tmp_path):
        write_config(home, f"rsync:\n  backup_dir: {tmp_path / 'kept'}\n")
        write_job(home, "m", f"pairs:\n  - source: {tmp_path / 's'}\n    destination: {tmp_path / 'd'}\n")
        from app.config import load_config
        assert ops.writable_paths(load_config()) == sorted([str(home / "data"), str(tmp_path / "d"),
                                                            str(tmp_path / "kept")])

    def test_stop_job_signals_the_process_holding_the_lock(self, home):
        lock = runner.lock_path(jid("held"))
        code = ("import sys, time; sys.path.insert(0, %r); from app import locking; "
                "held = locking.acquire_lock(%r); print('locked', flush=True); time.sleep(60)") % (
                    str(Path(runner.__file__).parent.parent), lock)
        job = SimpleNamespace(job_id=jid("held"), name="held")
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            assert child.stdout.readline().strip() == "locked"
            assert ops.job_lock_info(jid("held"))["pid"] == child.pid
            assert ops.stop_job(job) is True
            assert child.wait(timeout=10) != 0
        finally:
            child.kill()
            child.wait()
        assert ops.stop_job(job) is False

    def test_stop_job_refuses_when_the_holder_is_unknown(self, home, monkeypatch):
        monkeypatch.setattr(ops, "job_lock_info", lambda name: {})
        with pytest.raises(ConfigError, match="process id"):
            ops.stop_job(SimpleNamespace(job_id="x", name="x"))
