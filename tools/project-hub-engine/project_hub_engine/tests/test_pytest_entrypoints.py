import subprocess
import sys


def _run_module(module: str):
    proc = subprocess.run(
        [sys.executable, "-m", module],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "FAILURES:" not in proc.stdout, proc.stdout
    assert " passed" in proc.stdout, proc.stdout


def test_hubaddr_suite():
    _run_module("project_hub_engine.tests.test_hubaddr")


def test_cache_suite():
    _run_module("project_hub_engine.tests.test_cache")


def test_vectors_suite():
    _run_module("project_hub_engine.tests.test_vectors")


def test_snapshot_suite():
    _run_module("project_hub_engine.tests.test_snapshot")
