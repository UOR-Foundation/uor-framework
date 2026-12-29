import tempfile
import unicodedata
import unittest
from pathlib import Path

from . import raw_matrix
from .conformance_status import KEYS, REGISTER, load, problems

RUN = "https://github.com/UOR-Foundation/uor-framework/actions/runs/1"


def report(*, met=True, profile=raw_matrix.PROFILE, names=("one", "two"), vectors=3):
    """A matrix report with the fields gate_met and problems read."""
    return {
        "profile": profile,
        "implementations": {name: {"entry": "none", "independent": True,
                                   "error_codes_checked": True} for name in names},
        "broken": [],
        "vectors": vectors,
        "categories": {"negative": {"vectors": vectors, "on_two": vectors if met else vectors - 1}},
        "failures": {name: {} for name in names},
    }


def green(**changes):
    register = {"slug": "uor-conformance", "gate": "4", "conformance_status": "green",
                "profile": raw_matrix.PROFILE, "implementation_a": "one",
                "implementation_b": "two", "vectors": "3", "evidence_run": RUN}
    return dict(register, **changes)


def parse(text):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "register.yaml"
        path.write_text(text, encoding="utf-8", newline="\n")
        return load(path)


class RegisterRules(unittest.TestCase):
    def test_green_stands_only_on_a_met_gate_with_hosted_evidence(self):
        self.assertTrue(raw_matrix.gate_met(report()))
        self.assertEqual(problems(green(), report()), [])
        self.assertTrue(problems(green(), report(met=False)))
        self.assertTrue(problems(green(), report(names=("one", "other"))))
        self.assertTrue(problems(green(), report(names=("one",))))
        self.assertTrue(problems(green(), report(vectors=4)))
        self.assertTrue(problems(green(implementation_b="one"), report()))
        self.assertTrue(problems(green(profile="rfc8785-nfc"), report(profile="rfc8785-nfc")))
        for evidence in ("", "local", "https://example.org/actions/runs/1", RUN + "/job/2",
                         "https://github.com/UOR-Foundation/prism/actions/runs/1"):
            self.assertTrue(problems(green(evidence_run=evidence), report()), evidence)

    def test_red_needs_no_evidence_and_unknown_status_is_refused(self):
        red = green(conformance_status="red", implementation_a="", implementation_b="",
                    vectors="", evidence_run="")
        self.assertEqual(problems(red, report()), [])
        self.assertEqual(problems(red, report(met=False)), [])
        self.assertTrue(problems(green(conformance_status="amber"), report()))
        self.assertTrue(problems(green(conformance_status="Green"), report()))
        self.assertTrue(problems(dict(red, slug="other"), report()))

    def test_only_flat_pairs_with_the_exact_keys_parse(self):
        good = "".join(f"{key}: x\n" for key in KEYS)
        self.assertEqual(tuple(parse("# note\n\n" + good)), KEYS)
        self.assertEqual(parse(good.replace("vectors: x", "vectors:"))["vectors"], "")
        for bad in (good + "slug: y\n", good + "extra: 1\n", good.replace("gate: x\n", ""),
                    good.replace("gate: x", "gate:  x"), good.replace("gate: x", "gate: x "),
                    good.replace("gate: x", " gate: x"), good.replace("gate: x", "gate:x"),
                    good.replace("gate: x", "gate:\n  nested: x"),
                    good.replace("gate: x", "- gate"), good.replace("\n", "\r\n")):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse(bad)


@unittest.skipUnless(unicodedata.unidata_version == raw_matrix.REFERENCE_UNICODE,
                     f"the uor-jcs-nfc reference needs Unicode {raw_matrix.REFERENCE_UNICODE}")
class LiveRegister(unittest.TestCase):
    def test_the_register_stands_against_the_matrix(self):
        register = load(REGISTER)
        self.assertEqual(register["slug"], "uor-conformance")
        if (register["conformance_status"] == "green"
                and register["implementation_a"] != raw_matrix.uor_addr_impl()["name"]):
            # The claim is about another uor-addr build. The command line
            # check fails closed here; this suite cannot judge it.
            self.skipTest(f"the register names {register['implementation_a']}")
        self.assertEqual(problems(register, raw_matrix.run(raw_matrix.PROFILE)), [])


if __name__ == "__main__":
    unittest.main()
