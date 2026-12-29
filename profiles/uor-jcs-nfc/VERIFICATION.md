# Repository verification

The [uor-jcs-nfc workflow](../../.github/workflows/uor-jcs-nfc.yml) at the repository root uses Python 3.12, then runs `cd conformance` and `PYTHONPATH=.. python run_mutants.py uor-jcs-nfc-vectors-v0.1-rc5.json`. Preserve the specification's distinct identity, explicit skipped rows and surviving mutants, and the Unicode version requirement. A passing historical RC5 replay is not a final registry publication.

The governance structure check in the source repository's [conformance workflow](.github/workflows/conformance.yml), which is inert here, was not carried over. It established structural hygiene only; semantic alignment, applicable authority and effective required status checks require separate evidence. Record exact tested revisions and actual results, including missing or unexecuted checks. Do not fabricate Qortara or product qualification.
