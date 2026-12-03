"""Shared fixtures for the workbench acceptance evaluations E01 to E12. The Learn server is the recorded fake; the
live check is separate (test_live_learn.py) and reported on its own."""

import pytest

from engines.workbench import journey
from engines.workbench.fakes import SpyLearn

SMALL = {"vm_count": 80, "application_count": 16, "database_count": 8}


@pytest.fixture(scope="session")
def full(tmp_path_factory):
    """One complete synthetic engagement: chat and six files in, internal and customer bid packs out."""
    repo = tmp_path_factory.mktemp("evals") / "repo"
    (repo / "engagements").mkdir(parents=True)
    spy = SpyLearn()
    bench = journey.run("eval-full", repo_root=repo, drivers=SMALL, time_limit=40, transport=spy)
    bench.spy = spy
    return bench
