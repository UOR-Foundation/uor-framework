import importlib.metadata
import json
from dataclasses import asdict, dataclass

from .cache import AddressCache


class UORAddressingError(RuntimeError):
    pass


@dataclass(frozen=True)
class Addressing:
    impl: str = "uor-addr"
    version: str = "0.3.0"
    profile: str = "uor-addr-1"

    def pin_key(self) -> str:
        return f"{self.impl}@{self.version}/{self.profile}"


def extract_label_digest(label: str) -> str:
    if not label.startswith("sha256:") or len(label) != 71:
        raise UORAddressingError(f"unexpected UOR label format: {label!r}")
    return label.split(":", 1)[1]


class UORJSONAddressor:
    """
    Pinned adapter for the authoritative UOR JSON realization.

    The engine uses this adapter for:
    - manifest and genesis addressing
    - JSON artifact content digests
    - ZIP entry-map content digests
    """

    def __init__(self, addressing: Addressing | None = None,
                 cache: AddressCache | None = None):
        self.addressing = addressing or Addressing()
        self.cache = cache
        self._kappa = None
        self._verified = False

    def _verify_runtime(self) -> None:
        if self._verified:
            return
        if self.addressing.impl != "uor-addr":
            raise UORAddressingError(
                f"unsupported addressing impl: {self.addressing.impl!r}"
            )
        try:
            installed = importlib.metadata.version("uor-addr")
        except importlib.metadata.PackageNotFoundError as exc:
            raise UORAddressingError("uor-addr package metadata is unavailable") from exc
        if installed != self.addressing.version:
            raise UORAddressingError(
                "uor-addr version mismatch: "
                f"engine pin={self.addressing.version!r}, runtime={installed!r}"
            )
        from uor_addr import kappa  # Imported lazily so packaging stays light.
        self._kappa = kappa
        self._verified = True

    def label_json_bytes(self, data: bytes) -> str:
        self._verify_runtime()
        if self.cache is None:
            return self._kappa.json_address(data)
        return self.cache.get_or_compute(data, self._kappa.json_address)

    def validate_raw_json_bytes(self, data: bytes) -> None:
        """
        Reject-only validation for raw JSON inputs.

        This gate is intentionally not a transform: it verifies that raw JSON
        text does not contain duplicate keys or non-finite numeric tokens, then
        passes the original bytes through unchanged to `uor-addr`.
        """
        text = data.decode("utf-8")

        def no_dupes(pairs):
            keys = [key for key, _ in pairs]
            if len(keys) != len(set(keys)):
                raise ValueError("duplicate keys")
            return dict(pairs)

        def reject_non_finite(token):
            raise ValueError(f"non-finite numeric token: {token}")

        json.loads(
            text,
            object_pairs_hook=no_dupes,
            parse_constant=reject_non_finite,
        )

    def label_raw_json_bytes_strict(self, data: bytes) -> str:
        self.validate_raw_json_bytes(data)
        return self.label_json_bytes(data)

    def digest_json_bytes(self, data: bytes, *, strict: bool = False) -> str:
        if strict:
            return extract_label_digest(self.label_raw_json_bytes_strict(data))
        return extract_label_digest(self.label_json_bytes(data))

    def label_json_value(self, value: dict) -> str:
        data = json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return self.label_json_bytes(data)

    def digest_json_value(self, value: dict) -> str:
        return extract_label_digest(self.label_json_value(value))

    def json_vector(self, value: dict) -> dict:
        data = json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        label = self.label_json_bytes(data)
        return {
            "addressing": asdict(self.addressing),
            "json_utf8": data.decode("utf-8"),
            "label": label,
            "digest": extract_label_digest(label),
        }
