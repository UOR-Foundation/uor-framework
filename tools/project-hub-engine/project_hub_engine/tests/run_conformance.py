import json
import os
import subprocess
from pathlib import Path

from project_hub_engine.addressing import Addressing, UORJSONAddressor
from project_hub_engine.conformance import run_conformance


HOLOGRAM_MODULE_ENV = "HOLOGRAM_UOR_MODULE"


def make_uor_adapter():
    addressor = UORJSONAddressor(Addressing())

    def adapter(value):
        raw = json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return addressor.label_json_bytes(raw)

    def raw(text: str):
        return addressor.label_json_bytes(text.encode("utf-8"))

    adapter.raw = raw
    return adapter


def find_hologram_module():
    override = os.environ.get(HOLOGRAM_MODULE_ENV)
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return path
        raise FileNotFoundError(
            f"{HOLOGRAM_MODULE_ENV} points to a missing file: {path}"
        )

    return None


def make_hologram_adapter():
    module_path = find_hologram_module()
    if module_path is None:
        return None

    bridge = Path(__file__).with_name("hologram_peer.mjs")

    def adapter(value):
        payload = json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        proc = subprocess.run(
            ["node", str(bridge), str(module_path), payload],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = proc.stderr.strip() or proc.stdout.strip() or (
                f"node exited with code {proc.returncode}"
            )
            raise RuntimeError(detail)
        return proc.stdout.strip()

    adapter.forbidden_keys = {"id", "alsoKnownAs"}
    adapter.source = str(module_path)
    return adapter


def configured_peers():
    peers = {}
    hologram = make_hologram_adapter()
    if hologram is not None:
        peers["hologram"] = hologram
    if os.environ.get("NEST_UOR_PEER") == "1":
        from nest_uor.canon import address

        def nest_digest(value):
            # Only compare digest bytes. The full ruleset-tagged addresses differ.
            tag, sep, digest = address(value).rpartition(":")
            if not sep or tag != "uor:jcs1-sha256" or len(digest) != 64:
                raise ValueError("Unexpected Nest profile or digest")
            bytes.fromhex(digest)
            return "sha256:" + digest

        peers["nanda"] = nest_digest
    return peers


if __name__ == "__main__":
    vectors_path = Path(__file__).with_name("vectors") / "uor-conformance-vectors-1.json"
    peers = configured_peers()
    results = run_conformance(
        make_uor_adapter(),
        vectors_path=vectors_path,
        name="uor-addr 0.3.0 (Python binding)",
        cross_impl_adapters=peers,
    )
    raise SystemExit(0 if results["failed"] == 0 and results["skipped"] == 0 else 1)
