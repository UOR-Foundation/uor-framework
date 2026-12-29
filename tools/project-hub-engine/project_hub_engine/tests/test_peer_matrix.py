import unittest

from .peer_matrix import compare
from .run_conformance import make_uor_adapter


class PeerMatrixTests(unittest.TestCase):
    def test_replay_and_missing_parser_coverage(self):
        reference = make_uor_adapter()
        rows = compare("decoded", lambda value: reference(value))
        self.assertEqual({k for k, v in rows.items() if v is None}, {"X1", "X2", "X3"})
        for key in ("A1", "R1", "R2", "R3", "R6", "R7", "C1", "genesis", "manifest"):
            self.assertIs(rows[key], True)

    def test_prediction_is_not_agreement(self):
        reference = make_uor_adapter()
        def divergent(value):
            if "１" in value or value.get("schema", "").startswith("project-hub"):
                return "sha256:" + "0" * 64
            return reference(value)
        rows = compare("divergent", divergent)
        self.assertIs(rows["C1"], False)
        self.assertIs(rows["manifest"], False)

    def test_bad_label_fails_even_on_equality_cases(self):
        with self.assertRaises(ValueError):
            compare("malformed", lambda _: "sha256:invalid")

    def test_replay_obeys_peer_field_rules(self):
        def peer(value):
            self.fail("peer must not be called before checking replay fields")
        peer.forbidden_keys = {"nonce"}
        with self.assertRaisesRegex(ValueError, "nonce"):
            compare("restricted", peer)
