"""Instance names of the manual run unit (`<base>-run@<job_id>.<flags>.service`).

systemctl cannot pass arguments, so the job and its options travel in the instance name: `<job_id>.<flags>`, where
flags is `dry` or `run` (none).
"""

import re
from typing import Optional

_INSTANCE = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.(run|dry)$")


def instance_name(job_id: str, dry_run: bool = False) -> str:
    return f"{job_id}.{'dry' if dry_run else 'run'}"


def parse_instance(text: str) -> Optional[dict]:
    """{'job_id', 'dry_run'} for a valid instance name, else None."""
    match = _INSTANCE.fullmatch(text)
    if match is None:
        return None
    return {"job_id": match.group(1), "dry_run": match.group(2) == "dry"}
