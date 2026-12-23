"""Run raw-byte vectors against every implementation that owns a parser entry point.

A row is credited only when the implementation itself received the document
bytes. Peers that accept decoded values only are listed with the reason and
are never scored here.
"""
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import sys
import unicodedata
from pathlib import Path

from project_hub_engine.addressing import Addressing, UORJSONAddressor

ROOT = Path(__file__).with_name("vectors")
SUPPLEMENT = ROOT / "gate4-raw-vectors-1.json"
REPLAY = ROOT / "project-hub-synthetic-v1.json"
REFERENCE_ENV = "UOR_JCS_NFC_DIR"
REFERENCE_CORPUS = "uor-jcs-nfc-vectors-v0.1-rc5.json"
REFERENCE_CORPUS_SHA256 = "63b2bc42f69058731475372f3d1a97fc01862692c6900a036861a155c0e95e1b"
REFERENCE_UNICODE = "15.0.0"

# The digest context the gate is bound to: profiles/uor-jcs-nfc/SPEC.md at
# version 1.1, which admits integer number tokens only. It is the only
# canonicalization specification in this repository. The other value,
# "rfc8785-nfc", is RFC 8785 with NFC and with float admission. It is kept as
# a diagnostic and can never report the gate as met. The two agree on member
# order, NFC and duplicate names. They differ on number tokens.
GATE_PROFILE = "uor-jcs-nfc-1.1"
PROFILE = GATE_PROFILE
PROFILES = (GATE_PROFILE, "rfc8785-nfc")

# The uor-addr entry point that applies the bound profile's admission rules
# and reports its refusal codes. No published uor-addr has it. A binding
# without it is driven through its RFC 8785 entry point and fails the rows
# that only the bound profile refuses.
UOR_ADDR_PROFILE_ENTRY = "json_address_jcs_nfc"

# RFC 8785 canonical text for the corpus rows that only uor-jcs-nfc refuses.
RFC8785_NUMBER_ROWS = {
    "admit-fail-num-01": '{"n":1.5}',
    "admit-fail-num-02": '{"n":1}',
    "admit-fail-num-03": '{"n":1}',
    "admit-fail-num-04": '{"n":1}',
    "admit-fail-num-05": '{"n":1}',
    "admit-fail-num-06": '{"n":100}',
    "admit-fail-num-07": '{"n":1e+30}',
    "admit-fail-rng-01": '{"n":9007199254740992}',
    "admit-fail-rng-02": '{"n":-9007199254740992}',
}

# Corpus rows that sit on a boundary. Every other accepted row is positive.
CORPUS_EDGE = {
    "admit-ok-02", "admit-ok-03", "admit-ok-04", "admit-ok-08", "admit-ok-09",
    "admit-ok-11", "admit-ok-12", "admit-ok-13", "admit-ok-14", "admit-ok-15",
    "admit-ok-16", "uor-jcs-nfc-kat-05", "uor-jcs-nfc-kat-06", "uor-jcs-nfc-kat-08",
    "uor-jcs-nfc-kat-09", "uor-jcs-nfc-kat-11",
}

# Peers compared by peer_matrix on decoded values. Neither owns a function
# that takes document bytes or text, so there is nothing to drive here.
NO_RAW_ENTRY = {
    "hologram": "holo-uor.mjs exports jcs(value). The bridge calls JSON.parse first, "
                "so a raw document would test the JavaScript engine, not the peer.",
    "nanda": "nest_uor.canon.canonicalize(obj) and address(obj) take decoded Python "
             "values. The caller's json.loads would be the parser under test.",
}

CONTROL = b'{"control":1}'
CONTROL_DIGEST = "sha256:" + hashlib.sha256(CONTROL).hexdigest()


class Failure(Exception):
    """An implementation gave no label and did not refuse either."""


class Refusal(Exception):
    """An implementation refused the document through its own error type."""

    def __init__(self, code=None):
        super().__init__(code or "refused")
        self.code = code


def digest_of(canonical: str) -> str:
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def find_reference_dir():
    override = os.environ.get(REFERENCE_ENV)
    if override:
        return Path(override)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "profiles" / "uor-jcs-nfc"
        if (candidate / "uor_jcs_nfc_ref.py").is_file():
            return candidate
    return None


def uor_addr_impl(profile=PROFILE):
    import uor_addr

    name = f"uor-addr@{importlib.metadata.version('uor-addr')}"
    profile_entry = getattr(uor_addr.kappa, UOR_ADDR_PROFILE_ENTRY, None)
    if profile == GATE_PROFILE and profile_entry is not None:
        def label(data: bytes) -> str:
            try:
                return profile_entry(data)
            except uor_addr.AddressError as exc:
                code = getattr(exc, "code", None)
                if code is not None:
                    raise Refusal(code) from exc
                if exc.kind == "too-large":
                    raise MemoryError(exc.kind) from exc  # SPEC 3.10: a limit, not a refusal
                raise Failure(exc.kind) from exc

        return {"name": name, "label": label, "independent": True, "codes": True,
                "entry": f"uor_addr.kappa.{UOR_ADDR_PROFILE_ENTRY}(bytes)"}

    # The RFC 8785 entry point. Since 0.4.0 the default axis is BLAKE3 and the
    # SHA-256 axis is selected by algorithm 0.
    with_hash = getattr(uor_addr.kappa, "json_address_with_hash", None)
    sha256_default = uor_addr.kappa.json_address(CONTROL).startswith("sha256:")

    def label(data: bytes) -> str:
        try:
            if sha256_default or with_hash is None:
                return uor_addr.kappa.json_address(data)
            return with_hash(data, 0)
        except uor_addr.AddressError as exc:
            raise Refusal() from exc

    entry = ("uor_addr.kappa.json_address(bytes)" if sha256_default or with_hash is None
             else "uor_addr.kappa.json_address_with_hash(bytes, 0)")
    return {"name": name, "label": label, "independent": True, "entry": entry,
            "codes": False}


def reference_impl():
    directory = find_reference_dir()
    if directory is None:
        raise RuntimeError(f"uor_jcs_nfc_ref.py not found; set {REFERENCE_ENV}")
    if unicodedata.unidata_version != REFERENCE_UNICODE:
        raise RuntimeError(
            f"the reference needs Unicode {REFERENCE_UNICODE} (SPEC 1.3); "
            f"this runtime has {unicodedata.unidata_version}"
        )
    spec = importlib.util.spec_from_file_location(
        "uor_jcs_nfc_ref", directory / "uor_jcs_nfc_ref.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def label(data: bytes) -> str:
        try:
            return module.address_json(data)[1]
        except module.Refused as exc:
            raise Refusal(exc.code) from exc

    return {"name": "uor-jcs-nfc-ref", "label": label, "independent": True,
            "entry": "uor_jcs_nfc_ref.address_json(bytes)", "codes": True,
            "directory": directory}


def engine_strict_impl():
    import uor_addr

    addressor = UORJSONAddressor(Addressing())

    def label(data: bytes) -> str:
        try:
            return addressor.label_raw_json_bytes_strict(data)
        except (ValueError, uor_addr.AddressError) as exc:  # ValueError covers json and UTF-8
            raise Refusal() from exc

    # CPython's json module in front of uor-addr. It shares a parser with the
    # reference and a canonicalizer with uor-addr, so it earns no independence.
    return {"name": "project-hub-strict", "label": label, "independent": False,
            "entry": "UORJSONAddressor.label_raw_json_bytes_strict(bytes)", "codes": False}


def engine_pin_installed() -> bool:
    return importlib.metadata.version("uor-addr") == Addressing().version


def implementations(profile=PROFILE):
    impls = [uor_addr_impl(profile), reference_impl()]
    # The engine's strict gate only runs on the binding the engine pins. It is
    # not independent, so leaving it out changes no gate result.
    if engine_pin_installed():
        impls.append(engine_strict_impl())
    return impls


def raw_bytes(row) -> bytes:
    if "input_hex" in row:
        return bytes.fromhex(row["input_hex"])
    if "input_json" in row:
        return row["input_json"].encode("utf-8")
    spec = row["input_repeat"]
    return (spec["prefix"] * spec["count"]
            + spec["core"] * spec.get("core_count", 1)
            + spec["suffix"] * spec["count"]).encode("utf-8")


def supplement_rows(profile):
    doc = json.loads(SUPPLEMENT.read_text(encoding="utf-8"))
    for row in doc["vectors"]:
        row = dict(row, **row.get("profiles", {}).get(profile, {}))
        if "canonical" in row and row["digest"] != digest_of(row["canonical"]):
            raise ValueError(f"{row['id']}: digest does not match its canonical text")
        codes = {row["code"]} if row.get("code") and row["expect"] == "refuse" else None
        yield {"id": row["id"], "category": row["category"], "data": raw_bytes(row),
               "expect": row["expect"], "digest": row.get("digest"), "codes": codes}


def corpus_rows(profile, directory):
    path = directory / "conformance" / REFERENCE_CORPUS
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != REFERENCE_CORPUS_SHA256:
        raise ValueError(f"{path} is not the pinned RC5 corpus")
    for row in json.loads(blob)["vectors"]:
        if row["kind"] == "leaf_oracle":
            continue  # a number formatter row, not a document
        vector_id = row["id"]
        expect, digest, codes = "accept", row.get("expected_digest"), None
        if row["kind"] == "reject":
            expect, codes = "refuse", {row["expected_code"]}
            if row["expected_code"] == "E_JSON" and "E_NUM_TOKEN" in row["asserts"]:
                codes.add("E_NUM_TOKEN")  # SPEC 3.8 allows either
            if profile == "rfc8785-nfc" and vector_id in RFC8785_NUMBER_ROWS:
                expect, codes = "accept", None
                digest = digest_of(RFC8785_NUMBER_ROWS[vector_id])
        category = ("negative" if expect == "refuse"
                    else "edge" if vector_id in CORPUS_EDGE else "positive")
        yield {"id": vector_id, "category": category, "data": raw_bytes(row),
               "expect": expect, "digest": digest, "codes": codes}


def replay_rows():
    fixture = json.loads(REPLAY.read_text(encoding="utf-8"))
    official = fixture["official_vector"]
    yield {"id": "replay-A1", "category": "replay", "expect": "accept", "codes": None,
           "data": official["json_utf8"].encode("utf-8"), "digest": official["label"]}
    for key in ("genesis", "manifest"):
        data = json.dumps(fixture[key]["record"], ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
        yield {"id": f"replay-{key}", "category": "replay", "expect": "accept",
               "codes": None, "data": data, "digest": fixture[key]["label"]}


def all_rows(profile=PROFILE, directory=None):
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
    directory = directory or find_reference_dir()
    rows = [*corpus_rows(profile, directory), *supplement_rows(profile), *replay_rows()]
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate vector id")
    return rows


def score(impl, row):
    """True for the expected outcome, otherwise a short reason string."""
    try:
        got = impl["label"](row["data"])
    except Refusal as refusal:
        if row["expect"] == "accept":
            return "refused"
        if row["expect"] == "refuse" and impl["codes"] and row["codes"]:
            return True if refusal.code in row["codes"] else f"code {refusal.code}"
        if row["expect"] == "accept_or_no_value" and refusal.code is not None:
            # SPEC 3.10: a limit has no code. A coded refusal of a valid
            # document is a wrong answer, not a missing one.
            return f"refused with {refusal.code}"
        return True
    except (RecursionError, MemoryError) as exc:
        # SPEC 3.10: running out of resources is a failure, not a refusal.
        return True if row["expect"] == "accept_or_no_value" else type(exc).__name__
    except Failure as exc:
        return f"failed: {exc}"
    if row["expect"] == "refuse":
        return "accepted"
    if row["digest"] is None:
        return True  # the corpus pins admission only
    return True if got == row["digest"] else "wrong digest"


def check_control(impl):
    """Fail closed: a broken entry point must not pass every refusal row."""
    try:
        return impl["label"](CONTROL) == CONTROL_DIGEST
    except Exception:
        return False


def run(profile=PROFILE, impls=None):
    impls = impls if impls is not None else implementations(profile)
    rows = all_rows(profile)
    failures, broken = {}, []
    for impl in impls:
        if not check_control(impl):
            broken.append(impl["name"])
            failures[impl["name"]] = {row["id"]: "control input failed" for row in rows}
            continue
        outcome = {row["id"]: score(impl, row) for row in rows}
        failures[impl["name"]] = {k: v for k, v in outcome.items() if v is not True}
    independent = [impl["name"] for impl in impls if impl["independent"]]
    categories = {}
    for row in rows:
        passing = sum(row["id"] not in failures[name] for name in independent)
        bucket = categories.setdefault(row["category"], {"vectors": 0, "on_two": 0})
        bucket["vectors"] += 1
        bucket["on_two"] += passing >= 2
    return {
        "profile": profile,
        "unicode": unicodedata.unidata_version,
        "implementations": {impl["name"]: {"entry": impl["entry"],
                                           "independent": impl["independent"],
                                           "error_codes_checked": impl["codes"]}
                            for impl in impls},
        "no_raw_entry": NO_RAW_ENTRY,
        "broken": broken,
        "vectors": len(rows),
        "categories": categories,
        "failures": failures,
    }


def gate_met(report) -> bool:
    independent = [n for n, i in report["implementations"].items() if i["independent"]]
    # SPEC 6 item 3: a conforming implementation passes every vector with a
    # matching error code, so a refusal without a code is not enough here.
    codes = all(report["implementations"][n]["error_codes_checked"] for n in independent)
    return (report["profile"] == GATE_PROFILE and codes
            and len(independent) >= 2 and not report["broken"]
            and all(c["on_two"] == c["vectors"] for c in report["categories"].values()))


if __name__ == "__main__":
    report = run(sys.argv[1] if len(sys.argv) > 1 else PROFILE)
    print(json.dumps(report, indent=2, sort_keys=True))
    raise SystemExit(0 if gate_met(report) else 1)
