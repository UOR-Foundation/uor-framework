"""
Executable dependency-free suite for the Project Hub engine on the pinned UOR path.
"""

import json
import io
import zipfile

from project_hub_engine.addressing import Addressing, UORAddressingError, UORJSONAddressor
from project_hub_engine.diff import diff, proposed_rename_edges
from project_hub_engine.manifest import (
    EDGE_DERIVES_FROM,
    Manifest,
    add_edge,
    build_artifact,
    make_genesis,
)
from project_hub_engine.normalizers import (
    IDENTITY,
    JCS,
    TEXT,
    ZIP_ENTRIES,
    build_content_claim,
    normalizer_for,
    normalize_text_bytes,
    sha256_hex,
)


ADDRESSOR = UORJSONAddressor(Addressing())
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond), extra))
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  [{extra}]" if extra else ""))


def make_docx(mtime, reverse=False, body=b"<w:p>quarterly report</w:p>"):
    buf = io.BytesIO()
    items = [("word/document.xml", body), ("[Content_Types].xml", b"<Types/>")]
    if reverse:
        items = items[::-1]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in items:
            info = zipfile.ZipInfo(name, date_time=mtime)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buf.getvalue()


# --------------------------------------------------------------------------
# UOR JSON interop
# --------------------------------------------------------------------------
check(
    "uor: official JSON vector",
    ADDRESSOR.label_json_bytes(b'{"foo":"bar"}')
    == "sha256:7a38bf81f383f69433ad6e900d35b3e2385593f76a7b7ab5d4355b8ba41ee24b",
)

nfd = b'{"text":"Cafe\\u0301"}'
nfc = json.dumps({"text": "Caf\u00e9"}, ensure_ascii=False).encode("utf-8")
check(
    "uor: unicode-equivalent JSON agrees",
    build_content_claim(nfd, JCS, addressor=ADDRESSOR).digest
    == build_content_claim(nfc, JCS, addressor=ADDRESSOR).digest,
)

# --------------------------------------------------------------------------
# Drift: Office / ZIP
# --------------------------------------------------------------------------
a = make_docx((2026, 1, 1, 10, 0, 0))
b = make_docx((2026, 8, 13, 15, 30, 0), reverse=True)
check("docx: bytes differ across saves", sha256_hex(a) != sha256_hex(b))
check(
    "docx: content agrees across saves",
    build_content_claim(a, ZIP_ENTRIES, addressor=ADDRESSOR).digest
    == build_content_claim(b, ZIP_ENTRIES, addressor=ADDRESSOR).digest,
)

c = make_docx((2026, 1, 1, 10, 0, 0), body=b"<w:p>annual report</w:p>")
check(
    "docx: real content change is detected",
    build_content_claim(a, ZIP_ENTRIES, addressor=ADDRESSOR).digest
    != build_content_claim(c, ZIP_ENTRIES, addressor=ADDRESSOR).digest,
)

# --------------------------------------------------------------------------
# Drift: text
# --------------------------------------------------------------------------
crlf = b"\xef\xbb\xbf# Title\r\nCafe\xcc\x81 note\r\n\r\n\r\n"
lf = b"# Title\nCaf\xc3\xa9 note\n"
check("text: bytes differ (BOM/CRLF/NFD)", sha256_hex(crlf) != sha256_hex(lf))
check(
    "text: content agrees after normalization",
    build_content_claim(crlf, TEXT).digest == build_content_claim(lf, TEXT).digest,
)

hard_break = b"line one  \nline two\n"
no_break = b"line one\nline two\n"
check(
    "markdown: trailing spaces PRESERVED (hard line break)",
    build_content_claim(hard_break, TEXT).digest
    != build_content_claim(no_break, TEXT).digest,
    "stripping these would silently edit documents",
)
check("text: empty file normalizes to one LF", normalize_text_bytes(b"") == b"\n")
check("text: whitespace-only survives", normalize_text_bytes(b"   \n") == b"   \n")

# --------------------------------------------------------------------------
# Drift: JSON
# --------------------------------------------------------------------------
j1 = b'{"b": 2, "a": 1, "nested": {"z": null, "y": [1, 2]}}'
j2 = b'{"a":1,"nested":{"y":[1,2],"z":null},"b":2}'
check("json: bytes differ (key order/whitespace)", sha256_hex(j1) != sha256_hex(j2))
check(
    "json: content agrees under pinned UOR JSON path",
    build_content_claim(j1, JCS, addressor=ADDRESSOR).digest
    == build_content_claim(j2, JCS, addressor=ADDRESSOR).digest,
)

# --------------------------------------------------------------------------
# Dispatch
# --------------------------------------------------------------------------
check("dispatch: .md -> text", normalizer_for("docs/a.md") == TEXT)
check("dispatch: .docx -> zip", normalizer_for("r.docx") == ZIP_ENTRIES)
check("dispatch: .png -> identity", normalizer_for("i.png") == IDENTITY)
check("dispatch: .json5 -> text (not strict JSON)", normalizer_for("c.json5") == TEXT)

bad = build_artifact("bad", "broken.json", b"{not json", addressor=ADDRESSOR)
check("malformed .json falls back to identity", bad.normalizer == IDENTITY)
dup = build_artifact("dup", "dup.json", b'{"a":1,"a":2}', addressor=ADDRESSOR)
check("duplicate-key .json falls back to identity", dup.normalizer == IDENTITY)


class BrokenAddressor:
    addressing = ADDRESSOR.addressing

    def digest_json_bytes(self, data: bytes, *, strict: bool = False):
        raise UORAddressingError("simulated addressing outage")


try:
    build_artifact("boom", "good.json", b'{"a":1}', addressor=BrokenAddressor())
    check("addressing infrastructure errors are not downgraded to identity", False)
except UORAddressingError:
    check("addressing infrastructure errors are not downgraded to identity", True)

# --------------------------------------------------------------------------
# Manifest + genesis
# --------------------------------------------------------------------------
pid, _ = make_genesis("Synthetic Example", "example-author", ADDRESSOR)
pid2, _ = make_genesis("Synthetic Example", "example-author", ADDRESSOR)
check("genesis: same name -> different IDs (nonce works)", pid != pid2)

v1_entries = [
    build_artifact(
        "test-plan",
        "docs/test-plan.md",
        b"# Plan\nv1 body\n",
        addressor=ADDRESSOR,
        origin={"tool": "claude", "conversation": "abc123"},
    ),
    build_artifact("data", "data/results.json", b'{"n": 1}', addressor=ADDRESSOR),
]
m1 = Manifest(project_id=pid, version=1, entries=v1_entries, addressing=ADDRESSOR.addressing)
addr1 = m1.address(ADDRESSOR)
check("manifest: addressable", addr1.startswith("sha256:"), addr1[:24] + "...")

m1b = Manifest(
    project_id=pid,
    version=1,
    entries=list(reversed(v1_entries)),
    addressing=ADDRESSOR.addressing,
    created_at=m1.created_at,
)
check("manifest: entry order does not affect address", m1b.address(ADDRESSOR) == addr1)

# --------------------------------------------------------------------------
# Diff: rename, move, modify, drift
# --------------------------------------------------------------------------
v2_entries = [
    build_artifact(
        "plan-renamed",
        "docs/contamination-plan.md",
        b"# Plan\nv1 body\n",
        addressor=ADDRESSOR,
    ),
    build_artifact("data", "data/results.json", b'{"n": 2}', addressor=ADDRESSOR),
    build_artifact("new", "docs/notes.md", b"notes\n", addressor=ADDRESSOR),
]
changes = diff(list(v1_entries), v2_entries)
kinds = {change.kind for change in changes}
check(
    "diff: detects rename via content digest",
    "renamed" in kinds,
    str([f"{change.kind}:{change.slug}" for change in changes]),
)
check("diff: detects modification", "modified" in kinds)
check("diff: detects addition", "added" in kinds)
check(
    "diff: rename not double-counted as add+remove",
    not any(change.kind == "removed" and change.slug == "test-plan" for change in changes),
)

edges = proposed_rename_edges(changes)
check(
    "diff: rename proposed at layer 3",
    edges and edges[0]["layer"] == 3,
    "inference proposes; confirmation promotes",
)

same_prev = [
    build_artifact("a1", "a/one.md", b"same\n", addressor=ADDRESSOR),
    build_artifact("a2", "b/two.md", b"same\n", addressor=ADDRESSOR),
]
same_next = [
    build_artifact("b1", "c/one.md", b"same\n", addressor=ADDRESSOR),
    build_artifact("b2", "d/two.md", b"same\n", addressor=ADDRESSOR),
]
stable_renames = [
    change
    for change in diff(same_prev, same_next)
    if change.kind == "renamed"
]
check(
    "diff: identical-content rename pairing is deterministic",
    [(change.from_path, change.to_path) for change in stable_renames]
    == [("a/one.md", "c/one.md"), ("b/two.md", "d/two.md")],
)

moved_prev = [build_artifact("test-plan", "a/x.md", b"same\n", addressor=ADDRESSOR)]
moved_next = [build_artifact("test-plan", "b/x.md", b"same\n", addressor=ADDRESSOR)]
move_changes = diff(moved_prev, moved_next)
check(
    "diff: slug-matched move is declared, not inferred",
    move_changes and move_changes[0].kind == "moved",
)

drift_prev = [build_artifact("rpt", "r.docx", a, addressor=ADDRESSOR)]
drift_next = [build_artifact("rpt", "r.docx", b, addressor=ADDRESSOR)]
drift_changes = diff(drift_prev, drift_next)
check(
    "diff: re-export drift flagged as drift, not a content change",
    drift_changes and "drift" in (drift_changes[0].detail or ""),
    drift_changes[0].detail if drift_changes else "no change",
)

# --------------------------------------------------------------------------
# Edges: layering discipline is enforced
# --------------------------------------------------------------------------
m2 = Manifest(
    project_id=pid,
    version=2,
    entries=v2_entries,
    parent=addr1,
    addressing=ADDRESSOR.addressing,
)
add_edge(m2, EDGE_DERIVES_FROM, "docs/report.pdf", "docs/report.md", layer=2)
check("edge: declared edge accepted", len(m2.edges) == 1)

try:
    add_edge(m2, EDGE_DERIVES_FROM, "x", "y", layer=3)
    check("edge: layer-3 without confidence rejected", False)
except ValueError:
    check("edge: layer-3 without confidence rejected", True)

try:
    add_edge(m2, EDGE_DERIVES_FROM, "x", "y", layer=2, confidence=0.9)
    check("edge: layer-2 with confidence rejected", False)
except ValueError:
    check("edge: layer-2 with confidence rejected", True)

m_edges_a = Manifest(
    project_id=pid,
    version=3,
    entries=v2_entries,
    parent=addr1,
    addressing=ADDRESSOR.addressing,
    created_at=m2.created_at,
)
add_edge(m_edges_a, EDGE_DERIVES_FROM, "x", "y", layer=3, confidence=0.5, note="first")
add_edge(m_edges_a, EDGE_DERIVES_FROM, "x", "y", layer=3, confidence=0.8, note="second")
m_edges_b = Manifest(
    project_id=pid,
    version=3,
    entries=v2_entries,
    parent=addr1,
    addressing=ADDRESSOR.addressing,
    created_at=m2.created_at,
)
add_edge(m_edges_b, EDGE_DERIVES_FROM, "x", "y", layer=3, confidence=0.8, note="second")
add_edge(m_edges_b, EDGE_DERIVES_FROM, "x", "y", layer=3, confidence=0.5, note="first")
check(
    "manifest: edge order is stable across insertion order",
    m_edges_a.address(ADDRESSOR) == m_edges_b.address(ADDRESSOR),
)

# --------------------------------------------------------------------------
# Chain
# --------------------------------------------------------------------------
check("chain: v2 names v1 by address", m2.to_json()["parent"] == addr1)
_ = m2.address(ADDRESSOR)
m1.entries[0] = build_artifact(
    "test-plan", "docs/test-plan.md", b"# Plan\nTAMPERED\n", addressor=ADDRESSOR
)
check(
    "chain: tampering with v1 changes its address (orphans v2)",
    m1.address(ADDRESSOR) != addr1,
)

print()
passed = sum(1 for _, ok, _ in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} passed")
if passed != len(RESULTS):
    print("FAILURES:", [name for name, ok, _ in RESULTS if not ok])
