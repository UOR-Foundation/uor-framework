from dataclasses import dataclass

from .manifest import EDGE_RENAMES


@dataclass
class Change:
    kind: str
    slug: str | None = None
    path: str | None = None
    from_path: str | None = None
    to_path: str | None = None
    detail: str | None = None


def diff(prev_entries, next_entries):
    changes = []

    prev_by_slug = {artifact.slug: artifact for artifact in prev_entries if artifact.slug}
    next_by_slug = {artifact.slug: artifact for artifact in next_entries if artifact.slug}

    for slug in sorted(prev_by_slug.keys() & next_by_slug.keys()):
        prev_artifact, next_artifact = prev_by_slug[slug], next_by_slug[slug]
        if prev_artifact.identity_digest != next_artifact.identity_digest:
            changes.append(Change("modified", slug=slug, path=next_artifact.path))
        elif prev_artifact.path != next_artifact.path:
            changes.append(Change(
                "moved",
                slug=slug,
                from_path=prev_artifact.path,
                to_path=next_artifact.path,
                detail="slug-matched; identity declared, not inferred",
            ))
        elif prev_artifact.bytes_digest != next_artifact.bytes_digest:
            changes.append(Change(
                "modified",
                slug=slug,
                path=next_artifact.path,
                detail="bytes differ, content identical (re-export drift)",
            ))

    removed = {
        slug: prev_by_slug[slug]
        for slug in prev_by_slug.keys() - next_by_slug.keys()
    }
    added = {
        slug: next_by_slug[slug]
        for slug in next_by_slug.keys() - prev_by_slug.keys()
    }

    removed_by_digest = {}
    for artifact in sorted(
        removed.values(), key=lambda item: (item.path, item.slug or "")
    ):
        removed_by_digest.setdefault(artifact.identity_digest, []).append(artifact)

    renamed_slugs = set()
    for slug, artifact in sorted(
        added.items(), key=lambda item: (item[1].path, item[0])
    ):
        candidates = removed_by_digest.get(artifact.identity_digest)
        if candidates:
            old = candidates.pop(0)
            changes.append(Change(
                "renamed",
                slug=slug,
                from_path=old.path,
                to_path=artifact.path,
                detail="content digest identical; rename inferred (layer 3)",
            ))
            renamed_slugs.add(old.slug)
            renamed_slugs.add(slug)

    for slug, artifact in sorted(
        removed.items(), key=lambda item: (item[1].path, item[0])
    ):
        if slug not in renamed_slugs:
            changes.append(Change("removed", slug=slug, path=artifact.path))
    for slug, artifact in sorted(
        added.items(), key=lambda item: (item[1].path, item[0])
    ):
        if slug not in renamed_slugs:
            changes.append(Change("added", slug=slug, path=artifact.path))

    return changes


def proposed_rename_edges(changes):
    return [
        {
            "type": EDGE_RENAMES,
            "from": change.from_path,
            "to": change.to_path,
            "layer": 3,
            "confidence": 1.0,
            "note": "exact content-digest match; intent inferred",
        }
        for change in changes if change.kind == "renamed"
    ]
