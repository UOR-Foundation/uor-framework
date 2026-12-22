import argparse
import json
from pathlib import Path

from .snapshot import snapshot_project


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project-hub",
        description="Project Hub content-addressed local snapshot tooling.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    snapshot = subparsers.add_parser(
        "snapshot",
        help="Snapshot a local project tree into a versioned manifest bundle.",
    )
    snapshot.add_argument("project_root", help="Path to the project root to snapshot.")
    snapshot.add_argument(
        "--creator",
        help="Creator label stored with the project genesis. Defaults to the current user.",
    )
    snapshot.add_argument(
        "--project-name",
        help="Display name for the project. Defaults to the root folder name.",
    )
    snapshot.add_argument(
        "--state-root",
        help=(
            "Directory under which per-project state should be stored. "
            "Defaults to ~/.project-hub-engine."
        ),
    )
    snapshot.add_argument(
        "--state-dir",
        help="Exact state directory for this project. Overrides --state-root when set.",
    )
    snapshot.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Shell-style path pattern to exclude. May be passed multiple times.",
    )
    snapshot.add_argument(
        "--enable-pdf-text",
        action="store_true",
        help="Enable the declared but lossy PDF text path if your engine build supports it.",
    )
    snapshot.add_argument(
        "--json",
        action="store_true",
        help="Print the snapshot result as JSON instead of a human summary.",
    )
    return parser


def _print_snapshot_summary(result) -> None:
    change_bits = []
    for kind in sorted(result.change_counts):
        change_bits.append(f"{kind}={result.change_counts[kind]}")
    if not change_bits:
        change_bits.append("none")

    print(f"status: {'unchanged' if result.unchanged else 'updated'}")
    print(f"project: {result.project_name}")
    print(f"root: {result.project_root}")
    print(f"state: {result.state_dir}")
    print(f"version: {result.version}")
    print(f"project_id: {result.project_id}")
    print(f"manifest_address: {result.manifest_address}")
    print(f"entries: {result.entry_count}")
    print(f"skipped_symlinks: {result.skipped_symlink_count}")
    print(f"changes: {', '.join(change_bits)}")
    print(f"manifest_file: {result.manifest_path}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    assert args.command == "snapshot"

    try:
        result = snapshot_project(
            args.project_root,
            creator=args.creator,
            project_name=args.project_name,
            state_root=Path(args.state_root).expanduser() if args.state_root else None,
            state_dir=Path(args.state_dir).expanduser() if args.state_dir else None,
            exclude=args.exclude,
            enable_pdf_text=args.enable_pdf_text,
        )
    except ValueError as exc:
        parser.exit(2, f"error: {exc}\n")

    if args.json:
        print(json.dumps(result.to_json(), indent=2))
    else:
        _print_snapshot_summary(result)
    return 0
