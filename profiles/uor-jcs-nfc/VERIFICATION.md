# Repository verification

The existing conformance workflow uses Python 3.12, then runs `cd conformance` and `PYTHONPATH=.. python run_mutants.py uor-jcs-nfc-vectors-v0.1-rc5.json`. Preserve the specification's distinct identity, explicit skipped rows and surviving mutants, and the Unicode version requirement. A passing historical RC5 replay is not a final registry publication.

The governance structure check in [the existing CI workflow](.github/workflows/conformance.yml) inspects committed documents at the tested revision. It establishes structural hygiene only; semantic alignment, applicable authority and effective required status checks require separate evidence. Record exact tested revisions and actual results, including missing or unexecuted checks. Do not fabricate Qortara or product qualification.
