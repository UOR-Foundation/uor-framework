"""Compare the pinned JSON peers without treating predicted differences as passes."""
import json
import re
from pathlib import Path

from project_hub_engine.conformance import assert_adapter_vector_hygiene
from .run_conformance import configured_peers, make_uor_adapter

ROOT = Path(__file__).with_name("vectors")


def compare(name, adapter):
    suite = json.loads((ROOT / "uor-conformance-vectors-1.json").read_text(encoding="utf-8"))
    replay = json.loads((ROOT / "project-hub-synthetic-v1.json").read_text(encoding="utf-8"))
    for key in ("genesis", "manifest"):
        suite["absolute"].append({"id": key, "input": replay[key]["record"],
                                  "expect_label": replay[key]["label"]})
    assert_adapter_vector_hygiene(suite, adapter, name)

    def label(value):
        result = adapter(value)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", result):
            raise ValueError(f"{name} returned a malformed label")
        return result

    rows = {}
    for case in suite["absolute"]:
        rows[case["id"]] = label(case["input"]) == case["expect_label"]
    for case in suite["relational"]:
        equal = label(case["a"]) == label(case["b"])
        rows[case["id"]] = equal == {"equal": True, "distinct": False}[case["relation"]]
    for case in suite["cross_impl_only"]:
        rows[case["id"]] = label(case["input"]) == make_uor_adapter()(case["input"])
    # This comparison works on decoded values. Never credit a parser for
    # rejecting a raw document it never received.
    for case in suite["must_reject"]:
        rows[case["id"]] = None
    return rows


if __name__ == "__main__":
    peers = configured_peers()
    if set(peers) != {"hologram", "nanda"}:
        raise SystemExit("Both pinned Hologram and Nest peers are required")
    results = {name: compare(name, peer) for name, peer in peers.items()}
    print(json.dumps(results, indent=2, sort_keys=True))
    raise SystemExit(0 if all(v is True for row in results.values() for v in row.values()) else 1)
