import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
SNAP = os.environ.get("P1_SNAPSHOT", "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220")
WORK = os.path.join(ROOT, "tests", "_work")


@pytest.fixture(scope="session")
def stream():
    if not os.path.exists(os.path.join(SNAP, "G2_sensor_hour.parquet")):
        pytest.skip("snapshot not available")
    import replay
    return replay.build_stream(SNAP)
