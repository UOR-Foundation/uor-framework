import json
import unicodedata
import unittest

from . import raw_matrix
from .raw_matrix import (GATE_PROFILE, PROFILE, PROFILES, REFERENCE_UNICODE, Refusal, all_rows,
                         gate_met, run)

ADDR = raw_matrix.uor_addr_impl()["name"]
REFERENCE = "uor-jcs-nfc-ref"

NUMBER_ROWS = {f"admit-fail-num-0{n}" for n in range(1, 8)} | {
    "admit-fail-rng-01", "admit-fail-rng-02",
    "N-num-fraction-zero", "N-num-small-exponent", "N-num-huge-integer",
}
# An integer too long for CPython to convert. uor-addr 0.3.0 admits it as a
# float. The engine's strict gate refuses it, because CPython's parser does.
LONG_INTEGER_ROWS = {"N-num-range-4301-digits"}
# uor-addr through 0.4.0 sorts member names by code point. RFC 8785 3.2.3 and
# SPEC 4.5 require UTF-16 code units. The fix is the unreleased 0.5.0.
ORDER_ROWS = {"P-C1", "P-C1-reversed", "P-C1-nested", "P-C1-pua", "uor-jcs-nfc-kat-06"}
# uor-addr writes -0 as -0.0. RFC 8785 3.2.2.3 and SPEC 4.4 require 0.
NEGATIVE_ZERO_ROWS = {"uor-jcs-nfc-kat-11"}
# Characters Python's str.strip() removes that are not JSON whitespace. The
# reference used to accept them after the value (SPEC 3.3, RFC 8259 section 2).
TRAILING_ROWS = {"N-trail-vt", "N-trail-ff", "N-trail-nbsp", "N-trail-ls", "N-trail-fs",
                 "N-trail-nel", "N-trail-ps", "N-trail-ideographic-space"}
JSON_WHITESPACE = " \t\r\n"
# Float tokens uor-addr admits but does not write as ECMAScript does.
ADDR_NUMBER_FORMAT_ROWS = NUMBER_ROWS - {
    "admit-fail-num-01", "admit-fail-rng-01", "admit-fail-rng-02", "N-num-small-exponent",
}

# Every row that does not hold today, by implementation and profile. A fixed
# defect and a new one both change these sets, so neither can pass unnoticed.
# A uor-addr binding that is not listed has no accepted divergence: it must
# hold every row, or be listed here with the rows it fails.
ADDR_KNOWN = {
    "uor-addr@0.3.0": {
        "uor-jcs-nfc-1.1": NUMBER_ROWS | LONG_INTEGER_ROWS | ORDER_ROWS | NEGATIVE_ZERO_ROWS,
        "rfc8785-nfc": ADDR_NUMBER_FORMAT_ROWS | ORDER_ROWS | NEGATIVE_ZERO_ROWS,
    },
}
REFERENCE_KNOWN = {
    "uor-jcs-nfc-1.1": set(),
    "rfc8785-nfc": NUMBER_ROWS | LONG_INTEGER_ROWS,
}


def known(profile):
    addr = ADDR_KNOWN.get(ADDR, {}).get(profile, set())
    expected = {ADDR: addr, REFERENCE: REFERENCE_KNOWN[profile]}
    if raw_matrix.engine_pin_installed():
        expected["project-hub-strict"] = addr - LONG_INTEGER_ROWS
    return expected


def oracle(name, profile):
    """An implementation that gives every row its expected outcome."""
    rows = {}
    for row in all_rows(profile):
        # The same bytes can appear twice, once with a code or digest and once
        # with admission or refusal only. Keep the fuller expectation.
        seen = rows.setdefault(row["data"], dict(row))
        seen["codes"] = seen["codes"] or row["codes"]
        seen["digest"] = seen["digest"] or row["digest"]

    def label(data: bytes) -> str:
        if data == raw_matrix.CONTROL:
            return raw_matrix.CONTROL_DIGEST
        row = rows[data]
        if row["expect"] == "refuse":
            raise Refusal(next(iter(row["codes"])) if row["codes"] else None)
        return row["digest"]

    return {"name": name, "label": label, "independent": True, "entry": "oracle",
            "codes": True}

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
        self.assertEqual(len(rows), 151)
        self.assertEqual(rows["N-num-range-4301-digits"]["codes"], {"E_NUM_RANGE"})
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
        for profile in PROFILES:
            report = run(profile)
            expected = known(profile)
            self.assertEqual(report["broken"], [])
            got = {name: set(rows) for name, rows in report["failures"].items()}
            self.assertEqual(got, expected, profile)
            clean = not expected[ADDR] and not expected[REFERENCE]
            self.assertEqual(gate_met(report), profile == GATE_PROFILE and clean, profile)

    def test_gate_is_bound_to_the_integer_only_profile(self):
        self.assertEqual(GATE_PROFILE, "uor-jcs-nfc-1.1")
        self.assertEqual(PROFILE, GATE_PROFILE)
        bound = {row["id"]: row for row in all_rows(GATE_PROFILE)}
        floats = {row["id"]: row for row in all_rows("rfc8785-nfc")}
        for vector_id in NUMBER_ROWS:
            self.assertEqual(bound[vector_id]["expect"], "refuse", vector_id)
            self.assertEqual(floats[vector_id]["expect"], "accept", vector_id)
        # Two implementations that hold every row meet the gate under the bound
        # profile. The same under the float profile never does.
        for profile in PROFILES:
            report = run(profile, [oracle("one", profile), oracle("two", profile)])
            self.assertEqual(report["failures"], {"one": {}, "two": {}}, profile)
            self.assertEqual(gate_met(report), profile == GATE_PROFILE, profile)

    def test_gate_needs_error_codes_from_every_counted_implementation(self):
        silent = dict(oracle("silent", GATE_PROFILE), codes=False)
        report = run(GATE_PROFILE, [silent, oracle("coded", GATE_PROFILE)])
        self.assertEqual(report["failures"], {"silent": {}, "coded": {}})
        self.assertFalse(gate_met(report))

        def wrong_code(data: bytes) -> str:
            try:
                return silent["label"](data)
            except Refusal as exc:
                raise Refusal("E_JSON") from exc

        miscoded = dict(silent, name="miscoded", label=wrong_code, codes=True)
        failures = run(GATE_PROFILE, [miscoded])["failures"]["miscoded"]
        self.assertEqual(failures["admit-fail-str-01"], "code E_JSON")

    def test_profile_entry_point_is_used_only_where_the_binding_has_it(self):
        import uor_addr

        has_entry = hasattr(uor_addr.kappa, raw_matrix.UOR_ADDR_PROFILE_ENTRY)
        bound = raw_matrix.uor_addr_impl(GATE_PROFILE)
        self.assertEqual(raw_matrix.UOR_ADDR_PROFILE_ENTRY in bound["entry"], has_entry)
        self.assertEqual(bound["codes"], has_entry)
        floats = raw_matrix.uor_addr_impl("rfc8785-nfc")
        self.assertNotIn(raw_matrix.UOR_ADDR_PROFILE_ENTRY, floats["entry"])
        self.assertFalse(floats["codes"])

    def test_failure_without_a_refusal_is_not_credited(self):
        def fails(data: bytes) -> str:
            if data == raw_matrix.CONTROL:
                return raw_matrix.CONTROL_DIGEST
            raise raw_matrix.Failure("pipeline-failure")

        impl = {"name": "fails", "label": fails, "independent": True,
                "entry": "none", "codes": False}
        report = run(PROFILE, [impl])
        self.assertEqual(len(report["failures"]["fails"]), report["vectors"])

    def test_two_independent_parsers_and_no_credit_for_value_peers(self):
        report = run(PROFILE)
        independent = {name: info["entry"] for name, info in
                       report["implementations"].items() if info["independent"]}
        self.assertEqual(set(independent), {ADDR, REFERENCE})
        self.assertEqual(set(report["no_raw_entry"]), {"hologram", "nanda"})
        for peer in report["no_raw_entry"]:
            self.assertNotIn(peer, report["failures"])

    def test_duplicate_names_are_refused_by_both_parsers(self):
        report = run(PROFILE)
        for name in (ADDR, REFERENCE):
            self.assertFalse(DUPLICATE_ROWS & set(report["failures"][name]), name)

    def test_only_json_whitespace_may_follow_the_value(self):
        rows = {row["id"]: row for row in all_rows()}
        for vector_id in TRAILING_ROWS:
            self.assertEqual(rows[vector_id]["expect"], "refuse", vector_id)
        # Every character str.strip() or str.isspace() treats as space.
        spaces = [chr(c) for c in range(0x110000)
                  if not 0xD800 <= c <= 0xDFFF and (chr(c).isspace() or not chr(c).strip())]
        self.assertEqual(sorted(set(spaces) & set(JSON_WHITESPACE)), sorted(JSON_WHITESPACE))
        self.assertGreater(len(spaces), 20)
        reference = raw_matrix.reference_impl()["label"]
        addr = raw_matrix.uor_addr_impl()["label"]
        admitted = reference(b'{"a":1}')
        for ch in spaces:
            for document in ('{"a":1}' + ch, '{"a":1} ' + ch + ' '):
                data = document.encode("utf-8")
                if ch in JSON_WHITESPACE:
                    self.assertEqual(reference(data), admitted, hex(ord(ch)))
                    self.assertEqual(addr(data), admitted, hex(ord(ch)))
                    continue
                with self.assertRaises(Refusal, msg=hex(ord(ch))) as refused:
                    reference(data)
                self.assertEqual(refused.exception.code, "E_TRAILING", hex(ord(ch)))
                with self.assertRaises(Refusal, msg=hex(ord(ch))):
                    addr(data)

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
        self.assertNotIn("E-combining-run-64", failures)
        self.assertEqual(failures["E-combining-run-32"], "RecursionError")

    def test_coded_refusal_of_a_valid_document_is_not_a_missing_value(self):
        def refuse(code):
            def label(data: bytes) -> str:
                if data == raw_matrix.CONTROL:
                    return raw_matrix.CONTROL_DIGEST
                raise Refusal(code)
            return {"name": str(code), "label": label, "independent": True,
                    "entry": "none", "codes": True}

        report = run(PROFILE, [refuse(None), refuse("E_JSON")])
        for vector_id in ("E-depth-100000", "E-combining-run-64"):
            self.assertNotIn(vector_id, report["failures"]["None"])
            self.assertEqual(report["failures"]["E_JSON"][vector_id], "refused with E_JSON")


if __name__ == "__main__":
    unittest.main()
