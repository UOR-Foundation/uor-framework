import json
import secrets
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Optional

from .addressing import Addressing, UORAddressingError, UORJSONAddressor
from .normalizers import (
    IDENTITY,
    ContentClaim,
    ZipNormalizationLimits,
    build_content_claim,
    content_claim_from_digest,
    guess_media_type,
    normalizer_for,
    sha256_hex,
)


SCHEMA_MANIFEST = "project-hub/manifest/1"
SCHEMA_GENESIS = "project-hub/genesis/1"

EDGE_RENAMES = "renames"
EDGE_DERIVES_FROM = "derives-from"
EDGE_CONTAINS = "contains"
EDGE_SUPERSEDES = "supersedes"

_MALFORMED_VALUE_ERROR_PREFIXES = (
    "duplicate keys",
    "non-finite numeric token:",
    "unsafe zip path:",
    "duplicate zip entry:",
    "encrypted zip entry is not allowed:",
    "symlink zip entry is not allowed:",
    "zip entry count ",
    "zip expansion exceeds configured limit ",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def normalize_relative_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"path must be a safe relative path: {path!r}")
    if normalized.startswith("./"):
        pure = PurePosixPath(normalized[2:])
    normalized = str(pure)
    if normalized in ("", "."):
        raise ValueError(f"path must not be empty: {path!r}")
    return normalized


def _is_malformed_artifact_error(exc: Exception) -> bool:
    if isinstance(exc, UORAddressingError):
        return False
    if isinstance(
        exc,
        (UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile, NotImplementedError),
    ):
        return True
    if isinstance(exc, ValueError):
        return str(exc).startswith(_MALFORMED_VALUE_ERROR_PREFIXES)
    return False


@dataclass
class Artifact:
    slug: str
    path: str
    media_type: str
    size: int
    bytes_digest: str
    content: Optional[ContentClaim] = None
    origin: Optional[dict] = None

    def to_entry(self) -> dict:
        entry = {
            "slug": self.slug,
            "path": self.path,
            "media_type": self.media_type,
            "size": self.size,
            "bytes": {"alg": "sha256", "digest": self.bytes_digest},
        }
        if self.content is not None:
            entry["content"] = self.content.to_json()
        if self.origin:
            entry["origin"] = self.origin
        return entry

    @property
    def normalizer(self) -> str:
        return self.content.normalizer if self.content else IDENTITY

    @property
    def content_digest(self) -> str | None:
        return self.content.digest if self.content else None

    @property
    def identity_digest(self) -> str:
        return self.content.digest if self.content else self.bytes_digest


def build_artifact(slug: str, path: str, data: bytes, *,
                   addressor: UORJSONAddressor, origin=None, cache=None,
                   zip_limits: ZipNormalizationLimits | None = None,
                   enable_pdf_text: bool = False) -> Artifact:
    normalized_path = normalize_relative_path(path)
    requested_normalizer = normalizer_for(
        normalized_path, enable_pdf_text=enable_pdf_text
    )
    bytes_digest = sha256_hex(data)
    content = None

    if requested_normalizer != IDENTITY:
        cached = cache.get(bytes_digest, requested_normalizer) if cache else None
        if cached is not None:
            resolved_normalizer, content_digest = cached
            if resolved_normalizer != IDENTITY:
                content = content_claim_from_digest(resolved_normalizer, content_digest)
        else:
            resolved_normalizer = requested_normalizer
            try:
                content = build_content_claim(
                    data,
                    requested_normalizer,
                    addressor=addressor,
                    zip_limits=zip_limits,
                )
            except Exception as exc:
                if not _is_malformed_artifact_error(exc):
                    raise
                # Malformed files fall back to exact-byte identity rather than
                # guessing at structure. This is cached so broken files are not
                # reparsed every run.
                resolved_normalizer = IDENTITY
                content = None
            if cache:
                cache.put(
                    bytes_digest,
                    requested_normalizer,
                    resolved_normalizer,
                    content.digest if content else None,
                )

    return Artifact(
        slug=slug,
        path=normalized_path,
        media_type=guess_media_type(normalized_path),
        size=len(data),
        bytes_digest=bytes_digest,
        content=content,
        origin=origin,
    )


def make_genesis(name: str, creator: str, addressor: UORJSONAddressor, *,
                 created_at: str | None = None, nonce: str | None = None):
    record = {
        "schema": SCHEMA_GENESIS,
        "name": name,
        "creator": creator,
        "created_at": created_at or _now(),
        "nonce": nonce or secrets.token_hex(16),
    }
    return addressor.label_json_value(record), record


@dataclass
class Manifest:
    project_id: str
    version: int
    entries: list
    parent: Optional[str] = None
    edges: list = field(default_factory=list)
    addressing: Addressing = field(default_factory=Addressing)
    created_at: str = field(default_factory=_now)

    def to_json(self) -> dict:
        return {
            "schema": SCHEMA_MANIFEST,
            "project_id": self.project_id,
            "version": self.version,
            "parent": self.parent,
            "created_at": self.created_at,
            "addressing": asdict(self.addressing),
            "entries": [artifact.to_entry() for artifact in sorted(
                self.entries, key=lambda artifact: artifact.path
            )],
            "edges": sorted(
                self.edges,
                key=lambda edge: (
                    edge["type"],
                    edge["from"],
                    edge["to"],
                    edge.get("layer", 0),
                    edge.get("confidence", -1.0),
                    edge.get("note", ""),
                ),
            ),
        }

    def address(self, addressor: UORJSONAddressor) -> str:
        if self.addressing != addressor.addressing:
            raise ValueError(
                "manifest addressing pin does not match addressor pin: "
                f"{self.addressing.pin_key()} != {addressor.addressing.pin_key()}"
            )
        return addressor.label_json_value(self.to_json())


def add_edge(manifest: Manifest, edge_type: str, src: str, dst: str, *,
             layer: int = 2, confidence: float | None = None,
             note: str | None = None):
    if layer == 3 and confidence is None:
        raise ValueError("inferred (layer 3) edges require a confidence score")
    if layer == 2 and confidence is not None:
        raise ValueError("declared (layer 2) edges must not carry confidence")
    edge = {"type": edge_type, "from": src, "to": dst, "layer": layer}
    if confidence is not None:
        edge["confidence"] = confidence
    if note:
        edge["note"] = note
    manifest.edges.append(edge)
    return edge
