"""The automatic start: only with both connected, once per connection, not again within 12 hours."""
import os
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "auto_start.sh"


@pytest.fixture
def check(tmp_path):
    def run(phone: int, disk: int) -> bool:
        done = subprocess.run(["/bin/zsh", SCRIPT, "check"], capture_output=True, text=True, env={
            **os.environ, "WA_SUPPORT": str(tmp_path), "WA_TEST_PHONE": str(phone), "WA_TEST_DISK": str(disk)})
        assert done.returncode == 0, done.stderr
        started = done.stdout.strip() == "started"
        assert (tmp_path / "start-now").exists() == started
        (tmp_path / "start-now").unlink(missing_ok=True)
        return started
    run.folder = tmp_path
    return run


@pytest.mark.parametrize("phone, disk", [(0, 0), (1, 0), (0, 1)])
def test_needs_both(check, phone, disk):
    assert not check(phone, disk)


def test_starts_once_per_connection(check):
    assert check(1, 1)
    assert not check(1, 1)
    assert not check(0, 1)
    assert check(1, 1)


def test_order_does_not_matter(check):
    assert not check(1, 0)
    assert check(1, 1)


def test_waits_after_a_recent_backup(check):
    success = check.folder / "last-success"
    success.touch()
    assert not check(1, 1)
    check(0, 0)
    old = time.time() - 13 * 3600
    os.utime(success, (old, old))
    assert check(1, 1)
