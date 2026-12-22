import copy
import json
from pathlib import Path

from project_hub_engine.addressing import Addressing, UORJSONAddressor
from project_hub_engine.conformance import assert_adapter_vector_hygiene, run_conformance


RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  [{extra}]" if extra else ""))


FIXTURE = Path(__file__).with_name("vectors") / "project-hub-synthetic-v1.json"
VECTOR = json.loads(FIXTURE.read_text(encoding="utf-8"))
CONFORMANCE_FIXTURE = (
    Path(__file__).with_name("vectors") / "uor-conformance-vectors-1.json"
)
CONFORMANCE_VECTORS = json.loads(CONFORMANCE_FIXTURE.read_text(encoding="utf-8"))
ADDRESSOR = UORJSONAddressor(Addressing(**VECTOR["addressing"]))


class HologramLikeAdapter:
    forbidden_keys = {"id", "alsoKnownAs"}


check(
    "vector: official JSON label matches",
    ADDRESSOR.label_json_bytes(VECTOR["official_vector"]["json_utf8"].encode("utf-8"))
    == VECTOR["official_vector"]["label"],
)
check(
    "vector: genesis label matches",
    ADDRESSOR.label_json_value(VECTOR["genesis"]["record"]) == VECTOR["genesis"]["label"],
)
check(
    "vector: manifest label matches",
    ADDRESSOR.label_json_value(VECTOR["manifest"]["record"]) == VECTOR["manifest"]["label"],
)

try:
    assert_adapter_vector_hygiene(
        CONFORMANCE_VECTORS, HologramLikeAdapter(), "hologram"
    )
    check("conformance vectors: Hologram hygiene passes current set", True)
except ValueError as exc:
    check("conformance vectors: Hologram hygiene passes current set", False, str(exc))

bad_vectors = copy.deepcopy(CONFORMANCE_VECTORS)
bad_vectors["cross_impl_only"][0]["input"]["id"] = "did:holo:sha256:test"
try:
    assert_adapter_vector_hygiene(bad_vectors, HologramLikeAdapter(), "hologram")
    check("conformance vectors: Hologram hygiene rejects identity keys", False)
except ValueError as exc:
    check(
        "conformance vectors: Hologram hygiene rejects identity keys",
        "id" in str(exc),
        str(exc),
    )


def broken_raw_adapter(_value):
    return "sha256:test"


def broken_raw(_text):
    raise RuntimeError("adapter raw path is broken")


broken_raw_adapter.raw = broken_raw
conformance_result = run_conformance(
    broken_raw_adapter,
    vectors_path=CONFORMANCE_FIXTURE,
    name="broken-raw-adapter",
)
broken_rows = {
    vector_id: detail
    for vector_id, _gate, kind, ok, detail, _expected in conformance_result["rows"]
    if kind == "reject"
}
check(
    "conformance: reject gates fail closed when raw control is broken",
    conformance_result["failed"] >= len(CONFORMANCE_VECTORS["must_reject"])
    and all("control input failed" in detail for detail in broken_rows.values()),
)

print()
passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} passed")
if passed != len(RESULTS):
    print("FAILURES:", [name for name, ok in RESULTS if not ok])
