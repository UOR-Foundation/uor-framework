import hashlib
import io
import json
import mimetypes
import stat
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath


IDENTITY = "identity/1"
JCS = "jcs/rfc8785"
TEXT = "text/nfc-lf/1"
ZIP_ENTRIES = "zip/entries/1"
PDF_TEXT = "pdf/text/1"


@dataclass(frozen=True)
class ZipNormalizationLimits:
    max_entries: int = 10_000
    max_total_uncompressed_bytes: int = 200_000_000


@dataclass(frozen=True)
class ContentClaim:
    normalizer: str
    digest: str
    equivalence_scope: str
    lossy: bool = False
    integrity_use: bool = True
    alg: str = "sha256"

    def to_json(self) -> dict:
        data = {
            "normalizer": self.normalizer,
            "alg": self.alg,
            "digest": self.digest,
            "equivalence_scope": self.equivalence_scope,
            "lossy": self.lossy,
        }
        if not self.integrity_use:
            data["integrity_use"] = False
        return data


EQUIVALENCE_SCOPES = {
    JCS: "json+rfc8785+nfc",
    TEXT: "utf8-text+nfc+lf+one-final-lf",
    ZIP_ENTRIES: "zip-entry-bytes-as-json-map-via-uor-addr",
    PDF_TEXT: "pdf-text+nfc+lf+one-final-lf",
}


_BY_EXTENSION = {
    ".json": JCS,
    ".md": TEXT, ".markdown": TEXT, ".txt": TEXT, ".rst": TEXT,
    ".html": TEXT, ".htm": TEXT, ".css": TEXT, ".csv": TEXT, ".tsv": TEXT,
    ".yaml": TEXT, ".yml": TEXT, ".toml": TEXT, ".ini": TEXT,
    ".py": TEXT, ".js": TEXT, ".jsx": TEXT, ".ts": TEXT, ".tsx": TEXT,
    ".rs": TEXT, ".go": TEXT, ".c": TEXT, ".h": TEXT, ".cpp": TEXT,
    ".java": TEXT, ".rb": TEXT, ".sh": TEXT, ".sql": TEXT, ".lean": TEXT,
    ".jsonc": TEXT, ".json5": TEXT,
    ".docx": ZIP_ENTRIES, ".xlsx": ZIP_ENTRIES, ".pptx": ZIP_ENTRIES,
    ".odt": ZIP_ENTRIES, ".ods": ZIP_ENTRIES, ".odp": ZIP_ENTRIES,
    ".epub": ZIP_ENTRIES,
}


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def guess_media_type(path: str) -> str:
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def normalizer_for(path: str, *, enable_pdf_text: bool = False) -> str:
    lower = path.lower()
    if lower.endswith(".pdf"):
        return PDF_TEXT if enable_pdf_text else IDENTITY
    for ext, norm_id in _BY_EXTENSION.items():
        if lower.endswith(ext):
            return norm_id
    return IDENTITY


def normalize_text_bytes(data: bytes) -> bytes:
    """
    UTF-8 text, BOM dropped, CRLF/bare CR normalized to LF, NFC, one trailing LF.
    """
    text = data.decode("utf-8-sig")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFC", text)
    text = text.rstrip("\n")
    text += "\n"
    return text.encode("utf-8")


def content_claim_from_digest(normalizer_id: str, digest: str) -> ContentClaim:
    if normalizer_id == PDF_TEXT:
        return ContentClaim(
            normalizer=normalizer_id,
            digest=digest,
            equivalence_scope=EQUIVALENCE_SCOPES[normalizer_id],
            lossy=True,
            integrity_use=False,
        )
    return ContentClaim(
        normalizer=normalizer_id,
        digest=digest,
        equivalence_scope=EQUIVALENCE_SCOPES[normalizer_id],
        lossy=False,
    )


def build_content_claim(data: bytes, normalizer_id: str, *, addressor=None,
                        zip_limits: ZipNormalizationLimits | None = None) -> ContentClaim | None:
    if normalizer_id == IDENTITY:
        return None
    if normalizer_id == TEXT:
        digest = sha256_hex(normalize_text_bytes(data))
        return content_claim_from_digest(TEXT, digest)
    if normalizer_id == JCS:
        if addressor is None:
            raise ValueError("jcs/rfc8785 requires a UOR JSON addressor")
        digest = addressor.digest_json_bytes(data, strict=True)
        return content_claim_from_digest(JCS, digest)
    if normalizer_id == ZIP_ENTRIES:
        if addressor is None:
            raise ValueError("zip/entries/1 requires a UOR JSON addressor")
        digest = addressor.digest_json_bytes(
            _zip_entry_map_json_bytes(data, zip_limits or ZipNormalizationLimits())
        )
        return content_claim_from_digest(ZIP_ENTRIES, digest)
    if normalizer_id == PDF_TEXT:
        raise NotImplementedError("pdf/text/1 is declared but disabled in this engine")
    raise ValueError(f"unknown normalizer: {normalizer_id}")


def _zip_entry_map_json_bytes(data: bytes, limits: ZipNormalizationLimits) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > limits.max_entries:
            raise ValueError(
                f"zip entry count {len(infos)} exceeds limit {limits.max_entries}"
            )

        total_uncompressed = 0
        names_seen = set()
        entry_map = {}

        for info in infos:
            if info.filename.endswith("/"):
                continue
            _validate_zip_info(info, names_seen)
            total_uncompressed += info.file_size
            if total_uncompressed > limits.max_total_uncompressed_bytes:
                raise ValueError(
                    "zip expansion exceeds configured limit "
                    f"{limits.max_total_uncompressed_bytes}"
                )
            entry_map[info.filename] = sha256_hex(archive.read(info))

    # Stable JSON bytes for transport into the UOR JSON realization. These
    # bytes are not the canonical form; they are just one deterministic JSON
    # serialization of the entry map.
    return json.dumps(
        entry_map, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
        allow_nan=False,
    ).encode("utf-8")


def _validate_zip_info(info: zipfile.ZipInfo, names_seen: set[str]) -> None:
    name = info.filename
    if name in names_seen:
        raise ValueError(f"duplicate zip entry: {name!r}")
    names_seen.add(name)

    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise ValueError(f"unsafe zip path: {name!r}")
    if info.flag_bits & 0x1:
        raise ValueError(f"encrypted zip entry is not allowed: {name!r}")

    mode = (info.external_attr >> 16) & 0xFFFF
    if stat.S_IFMT(mode) == stat.S_IFLNK:
        raise ValueError(f"symlink zip entry is not allowed: {name!r}")
