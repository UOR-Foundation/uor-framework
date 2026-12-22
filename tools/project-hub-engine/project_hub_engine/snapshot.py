import fnmatch
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .cache import AddressCache, NormalizerCache
from .engine import ProjectHubEngine
from .manifest import Artifact, Manifest
from .normalizers import ContentClaim


STATE_SCHEMA = "project-hub/state/1"
DEFAULT_STATE_ROOT = Path.home() / ".project-hub-engine"
MANIFEST_FILENAME_RE = re.compile(r"^manifest-v(\d+)\.json$")
DEFAULT_EXCLUDED_DIR_NAMES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".idea",
        ".vscode",
        "dist",
        "build",
        ".next",
        ".turbo",
        ".cache",
    }
)


@dataclass(frozen=True)
class SnapshotResult:
    project_name: str
    project_root: str
    state_dir: str
    project_id: str
    version: int
    manifest_address: str
    manifest_path: str
    latest_path: str
    entry_count: int
    change_counts: dict[str, int]
    skipped_symlink_count: int
    unchanged: bool

    def to_json(self) -> dict:
        return {
            "project_name": self.project_name,
            "project_root": self.project_root,
            "state_dir": self.state_dir,
            "project_id": self.project_id,
            "version": self.version,
            "manifest_address": self.manifest_address,
            "manifest_path": self.manifest_path,
            "latest_path": self.latest_path,
            "entry_count": self.entry_count,
            "change_counts": dict(sorted(self.change_counts.items())),
            "skipped_symlink_count": self.skipped_symlink_count,
            "unchanged": self.unchanged,
        }


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    return slug or "project"


def _default_state_dir(project_root: Path, state_root: Path) -> Path:
    resolved = project_root.resolve()
    digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
    return state_root / f"{_safe_slug(resolved.name)}-{digest}"


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _should_exclude(relative_path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(relative_path, pattern) for pattern in patterns)


def _versioned_manifest_path(manifests_dir: Path, version: int) -> Path:
    return manifests_dir / f"manifest-v{version:04d}.json"


def _load_latest_bundle(latest_path: Path, manifests_dir: Path):
    latest_bundle = _read_json(latest_path)
    if latest_bundle is not None:
        manifest = latest_bundle.get("manifest") or {}
        version = manifest.get("version")
        bundle_path = (
            _versioned_manifest_path(manifests_dir, version)
            if isinstance(version, int)
            else latest_path
        )
        return latest_bundle, bundle_path, False

    if not manifests_dir.exists():
        return None, None, False

    history = []
    for path in manifests_dir.iterdir():
        match = MANIFEST_FILENAME_RE.match(path.name)
        if match is None or not path.is_file():
            continue
        history.append((int(match.group(1)), path))

    for _, path in sorted(history, reverse=True):
        bundle = _read_json(path)
        if bundle is not None:
            return bundle, path, True
    return None, None, False


def _collect_project_files(project_root: Path, exclude: tuple[str, ...]):
    files = []
    skipped_symlink_count = 0
    for current_root, dirnames, filenames in os.walk(project_root):
        current = Path(current_root)
        rel_dir = current.relative_to(project_root)
        rel_dir_str = "" if rel_dir == Path(".") else rel_dir.as_posix()

        kept_dirs = []
        for dirname in dirnames:
            rel_path = dirname if not rel_dir_str else f"{rel_dir_str}/{dirname}"
            full = current / dirname
            if dirname in DEFAULT_EXCLUDED_DIR_NAMES:
                continue
            if full.is_symlink():
                skipped_symlink_count += 1
                continue
            if _should_exclude(rel_path, exclude):
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in filenames:
            rel_path = filename if not rel_dir_str else f"{rel_dir_str}/{filename}"
            full = current / filename
            if full.is_symlink():
                skipped_symlink_count += 1
                continue
            if _should_exclude(rel_path, exclude):
                continue
            files.append((rel_path, full))
    return files, skipped_symlink_count


def _artifact_from_entry(entry: dict) -> Artifact:
    content_json = entry.get("content")
    content = None
    if content_json is not None:
        content = ContentClaim(
            normalizer=content_json["normalizer"],
            digest=content_json["digest"],
            equivalence_scope=content_json["equivalence_scope"],
            lossy=content_json.get("lossy", False),
            integrity_use=content_json.get("integrity_use", True),
            alg=content_json.get("alg", "sha256"),
        )
    return Artifact(
        slug=entry["slug"],
        path=entry["path"],
        media_type=entry["media_type"],
        size=entry["size"],
        bytes_digest=entry["bytes"]["digest"],
        content=content,
        origin=entry.get("origin"),
    )


def _change_counts(changes, entry_count: int, is_initial: bool) -> dict[str, int]:
    if is_initial:
        return {"added": entry_count} if entry_count else {}
    counts: dict[str, int] = {}
    for change in changes:
        counts[change.kind] = counts.get(change.kind, 0) + 1
    return counts


def _state_dir_is_within_root(root: Path, state_dir: Path) -> bool:
    try:
        state_dir.relative_to(root)
        return True
    except ValueError:
        return False


def snapshot_project(project_root, *, creator: str | None = None,
                     project_name: str | None = None,
                     state_root: Path | None = None,
                     state_dir: Path | None = None,
                     exclude: list[str] | tuple[str, ...] = (),
                     enable_pdf_text: bool = False) -> SnapshotResult:
    root = Path(project_root).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"project root must be a directory: {root}")

    exclude_patterns = tuple(exclude)
    state_root = (state_root or DEFAULT_STATE_ROOT).expanduser().resolve()
    state_dir = (
        state_dir.expanduser().resolve()
        if state_dir is not None
        else _default_state_dir(root, state_root).resolve()
    )
    if _state_dir_is_within_root(root, state_dir):
        raise ValueError(
            f"state directory must live outside the project root: {state_dir}"
        )

    metadata_path = state_dir / "project.json"
    latest_path = state_dir / "latest.json"
    manifests_dir = state_dir / "manifests"

    metadata = _read_json(metadata_path) or {}
    latest_bundle, latest_bundle_path, recovered_latest = _load_latest_bundle(latest_path, manifests_dir)
    prev_manifest_json = latest_bundle["manifest"] if latest_bundle else None

    effective_project_name = (
        project_name
        or metadata.get("project_name")
        or (latest_bundle or {}).get("project_name")
        or root.name
    )
    effective_creator = (
        creator
        or metadata.get("creator")
        or (latest_bundle or {}).get("creator")
    )
    if effective_creator is None:
        raise ValueError(
            "creator is required for the first snapshot; pass --creator <name>."
        )

    state_dir.mkdir(parents=True, exist_ok=True)
    manifests_dir.mkdir(parents=True, exist_ok=True)

    normalizer_cache = NormalizerCache(
        path=state_dir / "normalizer-cache.json"
    )
    address_cache = AddressCache(
        path=state_dir / "address-cache.json"
    )
    engine = ProjectHubEngine(
        normalizer_cache=normalizer_cache,
        address_cache=address_cache,
        enable_pdf_text=enable_pdf_text,
    )
    normalizer_cache.addressing = engine.addressing
    address_cache.addressing = engine.addressing

    project_id = metadata.get("project_id") or (prev_manifest_json or {}).get("project_id")
    if project_id is None:
        project_id, genesis = engine.make_genesis(effective_project_name, effective_creator)
        metadata["genesis"] = genesis

    metadata.update(
        {
            "schema": STATE_SCHEMA,
            "project_root": str(root),
            "project_name": effective_project_name,
            "creator": effective_creator,
            "project_id": project_id,
        }
    )

    prev_entries = (
        [_artifact_from_entry(entry) for entry in prev_manifest_json["entries"]]
        if prev_manifest_json
        else []
    )

    files, skipped_symlink_count = _collect_project_files(root, exclude_patterns)
    entries = []
    for rel_path, full_path in sorted(files):
        entries.append(
            engine.build_artifact_from_path(
                rel_path,
                full_path,
                stored_path=rel_path,
                origin={"tool": "project-hub-cli", "source_root": str(root)},
            )
        )

    changes = engine.diff_entries(prev_entries, entries) if prev_entries else []
    if prev_manifest_json and not changes:
        previous_version = prev_manifest_json["version"]
        previous_manifest_path = _versioned_manifest_path(manifests_dir, previous_version)
        if not previous_manifest_path.exists() and latest_bundle_path is not None:
            previous_manifest_path = latest_bundle_path
        _write_json_atomic(metadata_path, metadata)
        if recovered_latest and latest_bundle is not None:
            _write_json_atomic(latest_path, latest_bundle)
        normalizer_cache.save()
        address_cache.save()
        return SnapshotResult(
            project_name=effective_project_name,
            project_root=str(root),
            state_dir=str(state_dir),
            project_id=project_id,
            version=previous_version,
            manifest_address=latest_bundle["address"],
            manifest_path=str(previous_manifest_path),
            latest_path=str(latest_path),
            entry_count=len(entries),
            change_counts={},
            skipped_symlink_count=skipped_symlink_count,
            unchanged=True,
        )

    version = (prev_manifest_json["version"] + 1) if prev_manifest_json else 1
    parent = latest_bundle["address"] if latest_bundle else None
    edges = engine.proposed_rename_edges(changes)
    manifest = engine.build_manifest(
        project_id,
        version,
        entries,
        parent=parent,
        edges=edges,
    )
    manifest_address = engine.address_manifest(manifest)

    manifest_bundle = {
        "address": manifest_address,
        "manifest": manifest.to_json(),
        "project_root": str(root),
        "project_name": effective_project_name,
        "creator": effective_creator,
    }
    manifest_path = manifests_dir / f"manifest-v{version:04d}.json"
    _write_json_atomic(metadata_path, metadata)
    _write_json_atomic(manifest_path, manifest_bundle)
    _write_json_atomic(latest_path, manifest_bundle)
    normalizer_cache.save()
    address_cache.save()

    return SnapshotResult(
        project_name=effective_project_name,
        project_root=str(root),
        state_dir=str(state_dir),
        project_id=project_id,
        version=version,
        manifest_address=manifest_address,
        manifest_path=str(manifest_path),
        latest_path=str(latest_path),
        entry_count=len(entries),
        change_counts=_change_counts(changes, len(entries), prev_manifest_json is None),
        skipped_symlink_count=skipped_symlink_count,
        unchanged=False,
    )
