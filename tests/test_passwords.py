import os
import stat

import pytest

from app import __main__ as cli
from app import config, ops, passwords, runner, settings

from .conftest import write_config

REMOTE = "remotes:\n  nas2:\n    host: 127.0.0.1\n    module: m\n    user: jabs\n"


def write_secret(path, text="pw\n", mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)
    return path


class TestProblem:
    def test_a_usable_file_has_no_problem(self, tmp_path):
        assert passwords.problem(str(write_secret(tmp_path / "s"))) is None

    def test_a_missing_file(self, tmp_path):
        assert passwords.problem(str(tmp_path / "none")) == "not found"

    @pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o666])
    def test_a_file_others_can_read_is_refused_like_rsync_does(self, tmp_path, mode):
        assert "readable by other users" in passwords.problem(str(write_secret(tmp_path / "s", mode=mode)))

    @pytest.mark.parametrize("text", ["", "\n", "  \n\n"])
    def test_an_empty_file(self, tmp_path, text):
        assert "is empty" in passwords.problem(str(write_secret(tmp_path / "s", text=text)))

    def test_only_the_first_line_counts_so_more_are_flagged(self, tmp_path):
        path = write_secret(tmp_path / "s", text="one\ntwo\n")
        assert passwords.problem(str(path)) is None and passwords.extra_lines(str(path))
        assert not passwords.extra_lines(str(write_secret(tmp_path / "t", text="one\n\n")))


class TestEnsureFiles:
    def test_creates_the_directory_and_an_empty_private_file_for_each_remote(self, home):
        write_config(home, REMOTE)
        created = passwords.ensure_files(config.load_config())
        path = settings.SECRETS_DIR / "nas2.secret"
        assert created == [path] and path.read_text() == ""
        assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(settings.SECRETS_DIR.stat().st_mode) == 0o700

    def test_an_existing_file_is_never_touched(self, home):
        write_config(home, REMOTE)
        path = write_secret(settings.SECRETS_DIR / "nas2.secret", text="keep me\n", mode=0o640)
        assert passwords.ensure_files(config.load_config()) == []
        assert path.read_text() == "keep me\n" and stat.S_IMODE(path.stat().st_mode) == 0o640

    def test_an_explicit_path_is_the_users_own_and_is_not_created(self, home, tmp_path):
        write_config(home, REMOTE + f"    password_file: {tmp_path / 'mine.secret'}\n")
        assert passwords.ensure_files(config.load_config()) == [] and not (tmp_path / "mine.secret").exists()
        assert not settings.SECRETS_DIR.exists()

    def test_a_remote_without_a_user_has_no_file(self, home):
        write_config(home, "remotes:\n  open:\n    host: h\n    module: m\n")
        assert passwords.ensure_files(config.load_config()) == [] and passwords.remote_files(config.load_config()) == []

    def test_the_directory_alone(self, home):
        assert passwords.ensure_directory() is True and passwords.ensure_directory() is False
        assert stat.S_IMODE(settings.SECRETS_DIR.stat().st_mode) == 0o700

    def test_remote_files_say_which_are_defaults(self, home, tmp_path):
        write_config(home, REMOTE + "  other:\n    host: h\n    module: m\n    user: u\n"
                                    f"    password_file: {tmp_path / 'o.secret'}\n")
        assert [(e["name"], e["default"]) for e in passwords.remote_files(config.load_config())] == [
            ("nas2", True), ("other", False)]


class TestSecretsCommand:
    @pytest.fixture(autouse=True)
    def quiet(self, monkeypatch):
        monkeypatch.setattr(cli.settings, "load_env", lambda: None)

    def test_it_creates_what_is_missing_and_says_what_still_needs_a_password(self, home, capsys):
        write_config(home, REMOTE)
        assert cli.main(["secrets"]) == 1
        out = capsys.readouterr().out
        assert "created" in out and "TODO" in out and "is empty" in out
        assert (settings.SECRETS_DIR / "nas2.secret").exists()

    def test_it_succeeds_once_the_password_is_in(self, home, capsys):
        write_config(home, REMOTE)
        write_secret(settings.SECRETS_DIR / "nas2.secret")
        assert cli.main(["secrets"]) == 0
        assert "OK" in capsys.readouterr().out

    def test_with_no_remotes_it_only_makes_the_directory(self, home, capsys):
        write_config(home)
        assert cli.main(["secrets"]) == 0
        assert "no remote" in capsys.readouterr().out and settings.SECRETS_DIR.is_dir()

    def test_it_is_safe_to_repeat(self, home):
        write_config(home, REMOTE)
        cli.main(["secrets"])
        write_secret(settings.SECRETS_DIR / "nas2.secret", text="pw\n")
        cli.main(["secrets"])
        assert (settings.SECRETS_DIR / "nas2.secret").read_text() == "pw\n"


class TestWhereTheyAreChecked:
    def test_a_sync_to_a_remote_fails_early_naming_the_problem(self, home):
        write_config(home, REMOTE)
        cfg = config.load_config()
        assert "not found" in runner._check_password_file(cfg, "nas2")
        passwords.ensure_files(cfg)
        assert "is empty" in runner._check_password_file(cfg, "nas2")
        write_secret(settings.SECRETS_DIR / "nas2.secret", mode=0o644)
        assert "readable by other users" in runner._check_password_file(cfg, "nas2")
        os.chmod(settings.SECRETS_DIR / "nas2.secret", 0o600)
        assert runner._check_password_file(cfg, "nas2") is None

    def test_the_remotes_check_reports_it_without_connecting(self, home, monkeypatch):
        write_config(home, REMOTE)
        passwords.ensure_files(config.load_config())
        monkeypatch.setattr(ops.rsync, "list_entries", lambda *a, **k: pytest.fail("must not connect"))
        [result] = ops.check_remotes(config.load_config())
        assert result["ok"] is False and "password file is empty" in result["detail"]
