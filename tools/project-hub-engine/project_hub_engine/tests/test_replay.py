"""Historical outputs that must not move while the binding pin stays at 0.3.0."""
import importlib.metadata
import json
import unicodedata
import unittest
from pathlib import Path

import uor_addr

from project_hub_engine.addressing import Addressing, UORJSONAddressor
from . import raw_matrix

FIXTURE = json.loads(
    (Path(__file__).with_name("vectors") / "project-hub-synthetic-v1.json").read_text(encoding="utf-8")
)
A1 = "sha256:7a38bf81f383f69433ad6e900d35b3e2385593f76a7b7ab5d4355b8ba41ee24b"
GENESIS = "sha256:0ef88e9762fc02d68bfa5a8d62a55d3920e2f0068f82e3abbb30a1817abc555f"
MANIFEST = "sha256:1e651b2f101de9b10b7d170a38ceb11e14cc47ac6664fec11852fd22df5ed188"
# Code point order, as every uor-addr release through 0.4.0 computes it. The
# specified UTF-16 order gives 05c7d52a... and arrives with 0.5.0. Moving the
# pin needs a new fixture version, so this test must fail when that happens.
C1_UNDER_0_3_0 = "sha256:a9ae53c53a3275ecf0803b9a952acc63328b09ffb993210faefe1702145865fc"
C1_RAW = '{"\uff11":1,"\U0001d400":2}'.encode("utf-8")


def raw(record) -> bytes:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


class PinnedBindingReplay(unittest.TestCase):
    def test_binding_pin(self):
        self.assertEqual(importlib.metadata.version("uor-addr"), "0.3.0")
        self.assertEqual(Addressing().version, "0.3.0")
        self.assertEqual(FIXTURE["addressing"]["version"], "0.3.0")

    def test_a1_label(self):
        self.assertEqual(FIXTURE["official_vector"]["label"], A1)
        self.assertEqual(uor_addr.kappa.json_address(b'{"foo":"bar"}'), A1)

    def test_genesis_label(self):
        self.assertEqual(FIXTURE["genesis"]["label"], GENESIS)
        self.assertEqual(uor_addr.kappa.json_address(raw(FIXTURE["genesis"]["record"])), GENESIS)
        self.assertEqual(UORJSONAddressor().label_json_value(FIXTURE["genesis"]["record"]), GENESIS)

    def test_manifest_label(self):
        self.assertEqual(FIXTURE["manifest"]["label"], MANIFEST)
        self.assertEqual(FIXTURE["manifest"]["record"]["project_id"], GENESIS)
        self.assertEqual(uor_addr.kappa.json_address(raw(FIXTURE["manifest"]["record"])), MANIFEST)
        self.assertEqual(UORJSONAddressor().label_json_value(FIXTURE["manifest"]["record"]), MANIFEST)

    def test_c1_label_of_the_pinned_binding(self):
        self.assertEqual(uor_addr.kappa.json_address(C1_RAW), C1_UNDER_0_3_0)

    def test_duplicate_names_stay_refused(self):
        # 0.2.0 accepted this document. 0.3.0 is the first release that refuses it.
        for document in (b'{"a":1,"a":2}', b'{"a":1,"\\u0061":2}', b'{"x":{"a":1,"a":2}}'):
            with self.assertRaises(uor_addr.AddressError):
                uor_addr.kappa.json_address(document)
            with self.assertRaises(ValueError):
                UORJSONAddressor().label_raw_json_bytes_strict(document)


@unittest.skipUnless(unicodedata.unidata_version == raw_matrix.REFERENCE_UNICODE,
                     f"the uor-jcs-nfc reference needs Unicode {raw_matrix.REFERENCE_UNICODE}")
class SecondImplementationReplay(unittest.TestCase):
    """The same three records through the other parser, from raw bytes."""

    def setUp(self):
        self.label = raw_matrix.reference_impl()["label"]

    def test_a1_label(self):
        self.assertEqual(self.label(b'{"foo":"bar"}'), A1)

    def test_genesis_label(self):
        self.assertEqual(self.label(raw(FIXTURE["genesis"]["record"])), GENESIS)

    def test_manifest_label(self):
        self.assertEqual(self.label(raw(FIXTURE["manifest"]["record"])), MANIFEST)

    def test_c1_is_not_a_replay_vector_for_this_implementation(self):
        self.assertNotEqual(self.label(C1_RAW), C1_UNDER_0_3_0)


if __name__ == "__main__":
    unittest.main()
