import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from project_hub_engine.snapshot import snapshot_project


RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  [{extra}]" if extra else ""))


with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "demo-project"
    project_dir.mkdir()
    (project_dir / "README.md").write_text("# Demo\nhello\n", encoding="utf-8")
    (project_dir / "data.json").write_text('{"b":2,"a":1}', encoding="utf-8")
    (project_dir / ".git").mkdir()
    (project_dir / ".git" / "config").write_text("ignored\n", encoding="utf-8")
    (project_dir / "node_modules").mkdir()
    (project_dir / "node_modules" / "lib.js").write_text("ignored\n", encoding="utf-8")

    state_root = tmp_path / "state"
    first = snapshot_project(project_dir, creator="example-author", state_root=state_root)
    latest = json.loads(Path(first.latest_path).read_text(encoding="utf-8"))

    check("snapshot: first run starts at version 1", first.version == 1)
    check("snapshot: project id is a label", first.project_id.startswith("sha256:"))
    check("snapshot: default excludes keep noisy dirs out", first.entry_count == 2)
    check(
        "snapshot: first run records baseline as added",
        first.change_counts == {"added": 2},
        str(first.change_counts),
    )
    check(
        "snapshot: latest bundle stores matching address",
        latest["address"] == first.manifest_address,
    )

    (project_dir / "README.md").write_text("# Demo\nhello again\n", encoding="utf-8")
    (project_dir / "notes.md").write_text("new file\n", encoding="utf-8")
    (project_dir / "data.json").rename(project_dir / "renamed.json")

    second = snapshot_project(project_dir, state_root=state_root)
    second_bundle = json.loads(Path(second.manifest_path).read_text(encoding="utf-8"))

    check("snapshot: second run increments version", second.version == 2)
    check(
        "snapshot: second manifest parents the first address",
        second_bundle["manifest"]["parent"] == first.manifest_address,
    )
    check(
        "snapshot: change summary captures modification/add/rename",
        second.change_counts == {"added": 1, "modified": 1, "renamed": 1},
        str(second.change_counts),
    )
    check(
        "snapshot: caches are persisted",
        (Path(second.state_dir) / "normalizer-cache.json").exists()
        and (Path(second.state_dir) / "address-cache.json").exists(),
    )

    third = snapshot_project(project_dir, state_root=state_root)
    check("snapshot: unchanged run reuses version", third.version == second.version)
    check(
        "snapshot: unchanged run reuses manifest address",
        third.manifest_address == second.manifest_address,
    )
    check(
        "snapshot: unchanged run does not mint a new manifest file",
        third.manifest_path == second.manifest_path
        and not (Path(second.state_dir) / "manifests" / "manifest-v0003.json").exists(),
    )
    check(
        "snapshot: unchanged run reports no changes",
        third.change_counts == {} and third.unchanged,
        str({"change_counts": third.change_counts, "unchanged": third.unchanged}),
    )

    Path(third.latest_path).unlink()
    recovered = snapshot_project(project_dir, state_root=state_root)
    check(
        "snapshot: missing latest falls back to newest manifest",
        recovered.version == second.version
        and recovered.manifest_address == second.manifest_address
        and Path(recovered.latest_path).exists(),
    )

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "symlink-project"
    project_dir.mkdir()
    (project_dir / "real.txt").write_text("hello\n", encoding="utf-8")
    os.symlink(project_dir / "real.txt", project_dir / "link.txt")

    symlink_result = snapshot_project(
        project_dir,
        creator="example-author",
        state_root=tmp_path / "state",
    )
    check(
        "snapshot: skipped symlinks are surfaced",
        symlink_result.skipped_symlink_count == 1,
        str(symlink_result.skipped_symlink_count),
    )
    check(
        "snapshot: skipped symlinks are not counted as entries",
        symlink_result.entry_count == 1,
        str(symlink_result.entry_count),
    )

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "bad-state-project"
    project_dir.mkdir()
    (project_dir / "file.txt").write_text("hello\n", encoding="utf-8")

    try:
        snapshot_project(
            project_dir,
            creator="example-author",
            state_dir=project_dir / ".project-hub-state",
        )
    except ValueError as exc:
        bad_state_message = str(exc)
    else:
        bad_state_message = ""
    check(
        "snapshot: state dir under root is rejected",
        "outside the project root" in bad_state_message,
        bad_state_message,
    )

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "creator-project"
    project_dir.mkdir()
    (project_dir / "file.txt").write_text("hello\n", encoding="utf-8")

    try:
        snapshot_project(project_dir, state_root=tmp_path / "state")
    except ValueError as exc:
        creator_message = str(exc)
    else:
        creator_message = ""
    check(
        "snapshot: first run requires creator",
        "creator is required" in creator_message,
        creator_message,
    )

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "cli-project"
    project_dir.mkdir()
    (project_dir / "a.md").write_text("hello\n", encoding="utf-8")
    state_root = tmp_path / "cli-state"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_hub_engine",
            "snapshot",
            str(project_dir),
            "--creator",
            "example-author",
            "--state-root",
            str(state_root),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    payload = json.loads(proc.stdout)
    check("snapshot cli: exits cleanly", proc.returncode == 0, proc.stderr.strip())
    check(
        "snapshot cli: emits machine-readable result",
        payload["version"] == 1
        and payload["entry_count"] == 1
        and payload["skipped_symlink_count"] == 0
        and payload["unchanged"] is False,
        proc.stdout.strip(),
    )

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    project_dir = tmp_path / "cli-error-project"
    project_dir.mkdir()
    (project_dir / "a.md").write_text("hello\n", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_hub_engine",
            "snapshot",
            str(project_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    check(
        "snapshot cli: first run errors cleanly without creator",
        proc.returncode == 2 and "creator is required" in proc.stderr,
        proc.stderr.strip(),
    )

print()
passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} passed")
if passed != len(RESULTS):
    print("FAILURES:", [name for name, ok in RESULTS if not ok])
