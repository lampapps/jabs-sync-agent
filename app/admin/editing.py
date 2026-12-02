"""Editing a file in the system editor with validation, revert and follow-up, shared by the Jobs and Files tabs."""

import asyncio
import os
from pathlib import Path
from typing import Optional

from .. import config, ops, passwords
from .checks import check_file, managed_files, revert, snapshot, starter_text
from .editor import EditorError
from .logs import audit


def _load_config() -> Optional[config.Config]:
    try:
        return config.load_config()
    except config.ConfigError:
        return None


def _writable_paths() -> Optional[list]:
    """The directories the service must be able to write, or None while the configuration is unusable."""
    try:
        return ops.writable_paths(config.load_config())
    except config.ConfigError:
        return None


async def writable_paths_before() -> Optional[list]:
    """Snapshot of the service's writable directories, to compare after a change."""
    return await asyncio.to_thread(_writable_paths)


async def offer_reinstall_if_paths_changed(app, paths_before: Optional[list]) -> None:
    """After a change, offer to reinstall the units when the sandboxed service needs a directory it was not given.

    A directory that is no longer needed is harmless to leave writable, so removals are not offered.
    """
    paths_after = await asyncio.to_thread(_writable_paths)
    if paths_before is None or paths_after is None:
        return
    added = sorted(set(paths_after) - set(paths_before))
    if not added:
        return
    ok, _ = await app.confirm(
        "The service's writable directories changed",
        "The systemd service is sandboxed and may only write to the directories it was installed with. New:\n\n"
        + "\n".join(f"+ {p}" for p in added) + "\n\nReinstall the units now so syncs can write there?",
        confirm="Reinstall now")
    if ok:
        await app.reinstall_units()


async def offer_password_files(app) -> None:
    """After config.yaml changes, offer to create the empty password file of each remote that lacks one."""
    cfg = await asyncio.to_thread(_load_config)
    if cfg is None:
        return
    missing = [e for e in passwords.remote_files(cfg) if e["default"] and not Path(e["path"]).exists()]
    if not missing:
        return
    ok, _ = await app.confirm(
        "Password files for remotes",
        "These remotes read their password from a file that does not exist yet:\n\n"
        + "\n".join(f"  {e['name']}: {e['path']}" for e in missing)
        + "\n\nCreate them (empty, chmod 600) and open the first to enter the password?", confirm="Create and edit")
    if not ok:
        return
    created = await asyncio.to_thread(passwords.ensure_files, cfg)
    for path in created:
        audit("password file created", file=path.name)
    entry = entry_for_path(created[0]) if created else None
    if entry is not None:
        await edit_entry(app, entry)


async def edit_entry(app, entry: dict) -> bool:
    """Open `entry` in the editor and check it afterwards (edit again, revert or keep when invalid).

    Returns True when the file changed. Changes apply at the next tick; when the directories the sandboxed service
    may write change, offers to reinstall the units.
    """
    path = entry["path"]
    before = snapshot(path)
    paths_before = await asyncio.to_thread(_writable_paths)
    created = False
    if before is None and entry["kind"] == "secret":
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))  # never readable by others, even briefly
        created = True
    elif before is None:
        starter = starter_text(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        if starter is not None:
            path.write_text(starter, encoding="utf-8")
            created = True
    while True:
        try:
            await app.run_editor(path)
        except EditorError as exc:
            if created:
                revert(path, before)
            await app.error(str(exc))
            return False
        result = await asyncio.to_thread(check_file, entry)
        if result["state"] != "error":
            break
        choice = await app.choose(
            f"{entry['label']} is not valid", result["message"],
            [("Edit again", "again"), ("Revert my changes", "revert"), ("Keep it anyway", "keep")])
        if choice == "again":
            continue
        if choice == "keep":
            break
        revert(path, before)
        audit("file edit reverted", file=entry["label"])
        await app.show("Reverted", f"{path} was put back as it was before the edit.")
        return False
    if entry["kind"] == "env" and before is None and path.exists():
        path.chmod(0o600)
    if entry["kind"] == "secret" and path.exists():
        path.chmod(0o600)  # editors may recreate the file with the default mode
    if snapshot(path) == before:
        return False
    audit("file edited", file=entry["label"])
    app.notify(f"{entry['label']} saved; it applies at the next run")
    await offer_reinstall_if_paths_changed(app, paths_before)
    if entry["kind"] == "config":
        await offer_password_files(app)
    return True


def entry_for_path(path) -> Optional[dict]:
    """The managed-file entry for a file under config/, or None."""
    return next((e for e in managed_files() if e["path"] == Path(path)), None)
