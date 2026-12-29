"""Check the Gate 4 register against the raw matrix.

The register may say green only where the matrix gate is met by the two
implementations it names. Red needs no evidence and is always allowed.
"""
import json
import re
import sys
from pathlib import Path

from . import raw_matrix

REGISTER = Path(__file__).resolve().parents[2] / "data" / "uor-conformance.yaml"
KEYS = ("slug", "gate", "conformance_status", "profile", "implementation_a",
        "implementation_b", "vectors", "evidence_run")
STATUSES = ("red", "green")
LINE = re.compile(r"([a-z_]+):(?: (\S(?:.*\S)?))?")
HOSTED_RUN = re.compile(r"https://github\.com/UOR-Foundation/uor-framework/actions/runs/[0-9]+")


def load(path=REGISTER) -> dict:
    """Read the register. Anything but flat `key: value` lines is an error."""
    register = {}
    text = Path(path).read_bytes().decode("utf-8")  # no newline translation
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        match = LINE.fullmatch(line)
        if match is None:
            raise ValueError(f"line {number}: not a `key: value` pair")
        key, value = match.group(1), match.group(2) or ""
        if key in register:
            raise ValueError(f"line {number}: {key} appears twice")
        register[key] = value
    if tuple(register) != KEYS:
        raise ValueError(f"keys must be exactly {', '.join(KEYS)}, in that order")
    return register


def problems(register, report) -> list:
    """Why the register cannot stand against this matrix report. Empty when it can."""
    found = []
    if register["slug"] != "uor-conformance" or register["gate"] != "4":
        found.append("slug and gate must be uor-conformance and 4")
    if register["profile"] != raw_matrix.PROFILE:
        found.append(f"profile is {register['profile']!r}; the matrix is bound to "
                     f"{raw_matrix.PROFILE!r}")
    if register["conformance_status"] not in STATUSES:
        found.append(f"conformance_status must be one of {', '.join(STATUSES)}")
    if register["conformance_status"] != "green":
        return found
    if report["profile"] != register["profile"]:
        found.append("the report is for another profile")
    if not raw_matrix.gate_met(report):
        found.append("the register says green and the raw matrix gate is not met")
    independent = {name for name, info in report["implementations"].items()
                   if info["independent"]}
    named = {register["implementation_a"], register["implementation_b"]}
    if len(named) != 2 or named != independent:
        found.append(f"the register names {sorted(named)}; the matrix measured "
                     f"{sorted(independent)}")
    if register["vectors"] != str(report["vectors"]):
        found.append(f"vectors is {register['vectors']!r}; the matrix has {report['vectors']}")
    if HOSTED_RUN.fullmatch(register["evidence_run"]) is None:
        found.append("evidence_run must be the URL of a hosted workflow run in this repository")
    return found


def main() -> int:
    register = load()
    report = raw_matrix.run(raw_matrix.PROFILE)
    found = problems(register, report)
    print(json.dumps({"register": register, "gate_met_here": raw_matrix.gate_met(report),
                      "problems": found}, indent=2, sort_keys=True))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
