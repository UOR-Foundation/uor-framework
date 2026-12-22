from pathlib import Path

from .addressing import Addressing, UORJSONAddressor
from .cache import AddressCache, NormalizerCache
from .diff import diff, proposed_rename_edges
from .manifest import Manifest, build_artifact, make_genesis
from .normalizers import ZipNormalizationLimits


class ProjectHubEngine:
    def __init__(self, *, addressing: Addressing | None = None,
                 normalizer_cache: NormalizerCache | None = None,
                 address_cache: AddressCache | None = None,
                 zip_limits: ZipNormalizationLimits | None = None,
                 enable_pdf_text: bool = False):
        self.addressing = addressing or Addressing()
        self.address_cache = address_cache
        self.normalizer_cache = normalizer_cache
        self.zip_limits = zip_limits or ZipNormalizationLimits()
        self.enable_pdf_text = enable_pdf_text
        self.addressor = UORJSONAddressor(
            addressing=self.addressing,
            cache=self.address_cache,
        )

    def make_genesis(self, name: str, creator: str, *,
                     created_at: str | None = None, nonce: str | None = None):
        return make_genesis(
            name,
            creator,
            self.addressor,
            created_at=created_at,
            nonce=nonce,
        )

    def build_artifact(self, slug: str, path: str, data: bytes, *, origin=None):
        return build_artifact(
            slug,
            path,
            data,
            addressor=self.addressor,
            origin=origin,
            cache=self.normalizer_cache,
            zip_limits=self.zip_limits,
            enable_pdf_text=self.enable_pdf_text,
        )

    def build_artifact_from_path(self, slug: str, source_path, *,
                                 stored_path: str | None = None, origin=None):
        source = Path(source_path)
        if source.is_symlink():
            raise ValueError(f"symlink inputs are not allowed: {source}")
        data = source.read_bytes()
        path = stored_path or source.name
        return self.build_artifact(slug, path, data, origin=origin)

    def build_manifest(self, project_id: str, version: int, entries: list, *,
                       parent: str | None = None, edges: list | None = None,
                       created_at: str | None = None) -> Manifest:
        manifest = Manifest(
            project_id=project_id,
            version=version,
            entries=entries,
            parent=parent,
            edges=list(edges or []),
            addressing=self.addressing,
            created_at=created_at or Manifest.__dataclass_fields__["created_at"].default_factory(),
        )
        return manifest

    def address_manifest(self, manifest: Manifest) -> str:
        return manifest.address(self.addressor)

    def diff_entries(self, prev_entries, next_entries):
        return diff(prev_entries, next_entries)

    def proposed_rename_edges(self, changes):
        return proposed_rename_edges(changes)
