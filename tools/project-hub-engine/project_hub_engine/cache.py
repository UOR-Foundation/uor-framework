import hashlib
import json
import os
import tempfile
from dataclasses import asdict


CACHE_SCHEMA = "project-hub/normalizer-cache/1"
ADDRESS_CACHE_SCHEMA = "project-hub/address-cache/1"


class NormalizerCache:
    """
    Result cache for artifact normalization.

    Key:   (bytes_digest, normalizer_id, addressing_pin)
    Value: (resolved_normalizer_id, content_digest | None)
    """

    def __init__(self, path=None, addressing=None):
        self.path = path
        self.addressing = addressing
        self._entries = {}
        self.hits = 0
        self.misses = 0
        self.invalidated = False
        if path:
            self._load()

    @staticmethod
    def _key(bytes_digest, normalizer_id, addressing_pin):
        return f"{bytes_digest}|{normalizer_id}|{addressing_pin}"

    def _pin(self):
        if self.addressing is None:
            return "none"
        pin_key = getattr(self.addressing, "pin_key", None)
        if callable(pin_key):
            return pin_key()
        impl = getattr(self.addressing, "impl", "none")
        version = getattr(self.addressing, "version", "none")
        profile = getattr(self.addressing, "profile", "none")
        return f"{impl}@{version}/{profile}"

    def _addressing_json(self):
        return asdict(self.addressing) if self.addressing else None

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                doc = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        if doc.get("schema") != CACHE_SCHEMA or \
           doc.get("addressing") != self._addressing_json():
            self.invalidated = True
            return
        self._entries = doc.get("entries", {})

    def save(self):
        if not self.path:
            return
        doc = {
            "schema": CACHE_SCHEMA,
            "addressing": self._addressing_json(),
            "entries": self._entries,
        }
        directory = os.path.dirname(os.path.abspath(self.path)) or "."
        os.makedirs(directory, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(doc, handle, separators=(",", ":"), sort_keys=True)
            os.replace(temp_path, self.path)
        except BaseException:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise

    def get(self, bytes_digest, normalizer_id):
        key = self._key(bytes_digest, normalizer_id, self._pin())
        hit = self._entries.get(key)
        if hit is None:
            self.misses += 1
            return None
        self.hits += 1
        return hit["normalizer"], hit["content"]

    def put(self, bytes_digest, normalizer_id, resolved_normalizer, content_digest):
        key = self._key(bytes_digest, normalizer_id, self._pin())
        self._entries[key] = {
            "normalizer": resolved_normalizer,
            "content": content_digest,
        }

    def stats(self):
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "entries": len(self._entries),
            "hit_rate": round(self.hits / total, 4) if total else None,
            "invalidated_on_load": self.invalidated,
        }


class AddressCache:
    """
    Memoizes JSON-address results for the pinned UOR realization.

    The key is the SHA-256 of the provided JSON bytes plus the addressing pin.
    This is not a canonicalizer. False misses are fine; false hits are not.
    """

    def __init__(self, path=None, addressing=None):
        self.path = path
        self.addressing = addressing
        self._entries = {}
        self.hits = 0
        self.misses = 0
        self.invalidated = False
        if path:
            self._load()

    def _pin(self):
        impl = getattr(self.addressing, "impl", "none")
        version = getattr(self.addressing, "version", "none")
        profile = getattr(self.addressing, "profile", "none")
        return f"{impl}@{version}/{profile}"

    def _addressing_json(self):
        return asdict(self.addressing) if self.addressing else None

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                doc = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        if doc.get("schema") != ADDRESS_CACHE_SCHEMA or \
           doc.get("addressing") != self._addressing_json():
            self.invalidated = True
            return
        self._entries = doc.get("entries", {})

    def save(self):
        if not self.path:
            return
        doc = {
            "schema": ADDRESS_CACHE_SCHEMA,
            "addressing": self._addressing_json(),
            "entries": self._entries,
        }
        directory = os.path.dirname(os.path.abspath(self.path)) or "."
        os.makedirs(directory, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(doc, handle, separators=(",", ":"), sort_keys=True)
            os.replace(temp_path, self.path)
        except BaseException:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise

    def get_or_compute(self, json_bytes: bytes, compute):
        key = hashlib.sha256(json_bytes).hexdigest() + "|" + self._pin()
        hit = self._entries.get(key)
        if hit is not None:
            self.hits += 1
            return hit
        self.misses += 1
        label = compute(json_bytes)
        self._entries[key] = label
        return label

    def stats(self):
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "entries": len(self._entries),
            "hit_rate": round(self.hits / total, 4) if total else None,
            "invalidated_on_load": self.invalidated,
        }
