import json
import unicodedata
import unittest

from . import raw_matrix
from .raw_matrix import PROFILE, REFERENCE_UNICODE, Refusal, all_rows, gate_met, run

NUMBER_ROWS = {f"admit-fail-num-0{n}" for n in range(1, 8)} | {
    "admit-fail-rng-01", "admit-fail-rng-02",
    "N-num-fraction-zero", "N-num-small-exponent", "N-num-huge-integer",
}
# uor-addr through 0.4.0 sorts member names by code point. RFC 8785 3.2.3 and
# SPEC 4.5 require UTF-16 code units. The fix is the unreleased 0.5.0.
ORDER_ROWS = {"P-C1", "P-C1-reversed", "P-C1-nested", "P-C1-pua", "uor-jcs-nfc-kat-06"}
# uor-addr writes -0 as -0.0. RFC 8785 3.2.2.3 and SPEC 4.4 require 0.
NEGATIVE_ZERO_ROWS = {"uor-jcs-nfc-kat-11"}
# The reference strips trailing text with str.strip(), which also removes
# characters that are not JSON whitespace (SPEC 3.3, RFC 8259 section 2).
REFERENCE_TRAILING_ROWS = {"N-trail-vt", "N-trail-ff", "N-trail-nbsp", "N-trail-ls"}
# Float tokens uor-addr admits but does not write as ECMAScript does.
ADDR_NUMBER_FORMAT_ROWS = NUMBER_ROWS - {
    "admit-fail-num-01", "admit-fail-rng-01", "admit-fail-rng-02", "N-num-small-exponent",
}

# Every row that does not hold today, by profile and implementation. A fixed
# defect and a new one both change these sets, so neither can pass unnoticed.
KNOWN = {
    "uor-jcs-nfc-1.1": {
        "uor-addr@0.3.0": NUMBER_ROWS | ORDER_ROWS | NEGATIVE_ZERO_ROWS,
        "uor-jcs-nfc-ref": REFERENCE_TRAILING_ROWS,
    },
    "rfc8785-nfc": {
        "uor-addr@0.3.0": ADDR_NUMBER_FORMAT_ROWS | ORDER_ROWS | NEGATIVE_ZERO_ROWS,
        "uor-jcs-nfc-ref": NUMBER_ROWS | REFERENCE_TRAILING_ROWS,
    },
}
for _known in KNOWN.values():
    _known["project-hub-strict"] = _known["uor-addr@0.3.0"]

DUPLICATE_ROWS = {
    "X1", "N-dup-same-value", "N-dup-in-array", "N-dup-deep", "N-dup-nonadjacent",
    "N-dup-empty-name", "N-dup-nfc", "admit-fail-str-01", "admit-fail-str-02",
    "admit-fail-str-02b", "uor-jcs-nfc-fail-03",
}


@unittest.skipUnless(unicodedata.unidata_version == REFERENCE_UNICODE,
                     f"the uor-jcs-nfc reference needs Unicode {REFERENCE_UNICODE}")
class RawMatrixTests(unittest.TestCase):
    def test_vectors_pin_what_the_specification_says(self):
        rows = {row["id"]: row for row in all_rows()}
        self.assertEqual(len(rows), 144)
        self.assertEqual(rows["P-A1"]["digest"], rows["replay-A1"]["digest"])
        # UTF-16 order for C1, as already measured from both decoded-value peers.
        self.assertEqual(
            rows["P-C1"]["digest"],
            "sha256:05c7d52a4d1707689b620f9672547238ad89696481cd125cf838266fb86a6c69",
        )
        self.assertEqual(rows["P-C1"]["digest"], rows["P-C1-reversed"]["digest"])
        self.assertEqual(rows["P-nfc-value"]["digest"], rows["P-nfc-value-composed"]["digest"])
        self.assertEqual(rows["P-nfc-key"]["digest"], rows["P-nfc-key-composed"]["digest"])
        self.assertNotEqual(rows["P-no-nfkc"]["digest"], rows["P-ascii-digits"]["digest"])
        self.assertNotEqual(rows["P-int"]["digest"], rows["P-int-string"]["digest"])
        for category in ("positive", "negative", "edge", "replay"):
            self.assertTrue(any(row["category"] == category for row in rows.values()))

    def test_current_state_is_exactly_the_known_divergences(self):
        for profile, known in KNOWN.items():
            report = run(profile)
            self.assertEqual(report["broken"], [])
            got = {name: set(rows) for name, rows in report["failures"].items()}
            self.assertEqual(got, known, profile)
            self.assertFalse(gate_met(report))

    def test_two_independent_parsers_and_no_credit_for_value_peers(self):
        report = run(PROFILE)
        independent = {name: info["entry"] for name, info in
                       report["implementations"].items() if info["independent"]}
        self.assertEqual(set(independent), {"uor-addr@0.3.0", "uor-jcs-nfc-ref"})
        self.assertEqual(set(report["no_raw_entry"]), {"hologram", "nanda"})
        for peer in report["no_raw_entry"]:
            self.assertNotIn(peer, report["failures"])

    def test_duplicate_names_are_refused_by_both_parsers(self):
        report = run(PROFILE)
        for name in ("uor-addr@0.3.0", "uor-jcs-nfc-ref"):
            self.assertFalse(DUPLICATE_ROWS & set(report["failures"][name]), name)

    def test_decoded_value_adapter_cannot_pass_as_a_parser(self):
        reference = raw_matrix.reference_impl()

        def reparse(data: bytes) -> str:
            # What a decoded-value adapter does: a host parser, then the peer.
            try:
                text = json.dumps(json.loads(data), separators=(",", ":"))
            except ValueError as exc:
                raise Refusal() from exc
            return reference["label"](text.encode("utf-8"))

        adapter = {"name": "adapter", "label": reparse, "independent": True,
                   "entry": "json.loads", "codes": False}
        failures = set(run(PROFILE, [adapter])["failures"]["adapter"])
        # The host parser keeps the last duplicate and strips a byte order mark
        # before the peer sees anything, so those refusals cannot be credited.
        self.assertLessEqual(DUPLICATE_ROWS - {"N-dup-nfc", "uor-jcs-nfc-fail-03"}, failures)
        self.assertIn("admit-fail-str-05", failures)

    def test_broken_entry_point_fails_closed(self):
        def always_refuse(_data: bytes) -> str:
            raise Refusal()

        broken = {"name": "broken", "label": always_refuse, "independent": True,
                  "entry": "none", "codes": False}
        report = run(PROFILE, [broken, raw_matrix.reference_impl()])
        self.assertEqual(report["broken"], ["broken"])
        self.assertEqual(len(report["failures"]["broken"]), report["vectors"])
        self.assertFalse(gate_met(report))

    def test_resource_failure_is_not_a_refusal(self):
        def overflow(data: bytes) -> str:
            if data == raw_matrix.CONTROL:
                return raw_matrix.CONTROL_DIGEST
            raise RecursionError

        impl = {"name": "overflow", "label": overflow, "independent": True,
                "entry": "none", "codes": False}
        failures = run(PROFILE, [impl])["failures"]["overflow"]
        self.assertEqual(failures["X1"], "RecursionError")
        self.assertNotIn("E-depth-100000", failures)


if __name__ == "__main__":
    unittest.main()
