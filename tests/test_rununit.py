import pytest

from app import rununit

JOB_ID = "12345678-1234-4234-8234-123456789abc"


class TestInstanceNames:
    @pytest.mark.parametrize("dry_run, name", [(False, f"{JOB_ID}.run"), (True, f"{JOB_ID}.dry")])
    def test_round_trip(self, dry_run, name):
        assert rununit.instance_name(JOB_ID, dry_run) == name
        assert rununit.parse_instance(name) == {"job_id": JOB_ID, "dry_run": dry_run}

    @pytest.mark.parametrize("bad", [
        "", "run", JOB_ID, f"{JOB_ID}.", f"{JOB_ID}.fast", f"{JOB_ID}.dry-dry", f"{JOB_ID}.dry;id", f"{JOB_ID}.DRY",
        f"{JOB_ID}.dry-run", f"{JOB_ID.upper()}.run", "../x.run", f"{JOB_ID}.run.service", f" {JOB_ID}.run",
        f"{JOB_ID}.run\n",
    ])
    def test_anything_else_is_refused(self, bad):
        assert rununit.parse_instance(bad) is None
