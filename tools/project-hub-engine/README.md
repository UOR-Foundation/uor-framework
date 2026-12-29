# Project Hub Engine

This experimental Python tool snapshots local directories and compares content labels. It is isolated from the framework's Rust workspace, ontology, and release pipeline. It does not certify compliance. The Foundation distributes this snapshot under the repository MIT license.

Use Python 3.10 or newer in a clean virtual environment with the pinned uor-addr 0.3.0 binding available for your platform. Install from this directory with `python -m pip install .`. Run `project-hub snapshot --help` before choosing a directory and use only data you intend to index. The first snapshot requires a creator identifier.

## Local checks

From this directory run each test module. Check the pass totals and treat a FAILURES summary as failure even if a module exits normally.

```sh
python -m project_hub_engine.tests.test_hubaddr
python -m project_hub_engine.tests.test_cache
python -m project_hub_engine.tests.test_vectors
python -m project_hub_engine.tests.test_snapshot
```

The example genesis and manifest are synthetic. The expected labels are specific to the declared binding. Changing the creator or addressing profile requires new labels and a new fixture version.

## Independent comparison

Use Node.js and trusted local checkouts of the following optional peers. They are external dependencies and retain their own licenses.

- [Hologram module](https://github.com/Hologram-Technologies/hologram-technologies.github.io/blob/6fd45d326510adea45c64b6a80b80c9a10f45e02/usr/lib/holo/holo-uor.mjs) (MIT)
- [Nest UOR](https://github.com/The-UOR-Foundation-Archive/nest-uor/tree/ef683e401ee346d223591c4a882118a681825f5e) (Apache-2.0)
- [uor-addr binding](https://pypi.org/project/uor-addr/0.3.0/) (Apache-2.0)

Set HOLOGRAM_UOR_MODULE to the absolute path of the pinned module and add the Nest checkout's src directory to PYTHONPATH. Both mechanisms execute external code. Run only with reviewed local files.

```sh
NEST_UOR_PEER=1 python -m project_hub_engine.tests.run_conformance
```

Missing peers make the command exit unsuccessfully. C1 passes when it reproduces a predicted disagreement in Unicode key ordering. Nest compares the digest component after validating the profile tag. Hologram excludes identity fields, so the runner rejects those fields in peer comparisons. The peers do not provide raw JSON rejection coverage here. An all-green prediction run does not establish matching canonicalization, replay compatibility, or release readiness.

### Check peer agreement and replay

With the same two peers configured, run the stricter comparison.

```sh
NEST_UOR_PEER=1 python -m project_hub_engine.tests.peer_matrix
```

Each peer receives the absolute and relational vectors, the C1 ordering case and both synthetic replay records. A false result means disagreement even when the prediction suite anticipated it. A null result means the decoded-value adapter cannot exercise that raw JSON case. The command exits nonzero for either outcome or a missing peer. The historical key `nanda` identifies the Nest digest comparison only. This check cannot certify a NANDA SDK or satisfy the release gate on its own.

### Check raw input handling

The two commands above hand each peer a decoded value. This one hands the document bytes to every implementation that owns a parser. It needs Python 3.12, because the reference implementation requires Unicode 15.0.0, and a checkout of this repository, because it reads [the uor-jcs-nfc profile](../../profiles/uor-jcs-nfc/SPEC.md) and its RC5 corpus in place.

```sh
python -m project_hub_engine.tests.raw_matrix
python -m unittest project_hub_engine.tests.test_raw_matrix project_hub_engine.tests.test_replay
```

Two implementations are scored as independent. The installed uor-addr binding parses with its own Rust code. The profile's reference parses with CPython's `json` module through `uor_jcs_nfc_ref.address_json`. The engine's strict gate is listed too when the installed binding is the one the engine pins, but it is CPython's parser in front of uor-addr, so it counts for neither. Hologram and Nest take decoded values only. They are named in the output with the reason and are not scored.

The gate is bound to version 1.1 of the uor-jcs-nfc profile, which admits integer number tokens only. A document with `1.0` or `1e2` in it is refused, even though RFC 8785 would write a value for it. uor-addr is driven through `uor_addr.kappa.json_address_jcs_nfc` when the installed binding has that entry point. No published uor-addr has it. A binding without it is driven through `uor_addr.kappa.json_address`, which admits floats, so it fails the number rows.

The matrix runs 151 documents: the 56 runnable rows of the RC5 corpus, 92 rows in `vectors/gate4-raw-vectors-1.json` and the three synthetic replay records. Each added row carries its canonical text, and its digest is the SHA-256 of that text, so no implementation supplied an expected value. Rows cover duplicate names, invalid UTF-8, byte order marks, trailing content, number tokens, malformed JSON, member order, NFC, nesting depth and size. A document with members out of order or with decomposed strings is valid input under the profile. Those rows check the canonical result and are not refusals.

The command exits nonzero until every row holds on both independent implementations. It does not exit zero with a published uor-addr. With uor-addr 0.3.0 and the profile's version 1.1, these rows fail.

| Implementation | Rows | Cause |
|---|---|---|
| uor-addr 0.3.0 | 5 | Member names are sorted by code point. RFC 8785 section 3.2.3 and section 4.5 of the profile require UTF-16 code units. |
| uor-addr 0.3.0 | 1 | `-0` is written as `-0.0`. Section 4.4 requires `0`. |
| uor-addr 0.3.0 | 13 | Float tokens and integers beyond 2^53 − 1 are admitted. Section 3.5 refuses them. |

The reference holds every row. It used to accept U+000B, U+000C, U+00A0, U+2028 and the other characters Python's `str.strip()` removes after the value, where section 3.3 admits JSON whitespace only. Eight rows and one test over every such character keep that fixed. It also reported an integer of more than 4300 digits as malformed JSON, because CPython will not convert one. One row now requires `E_NUM_RANGE` for it.

Two rows carry a run of combining marks. Every implementation must normalize a run of 32. For a run of 64 an implementation gives the full digest or no value, as it does past its nesting limit. A refusal with one of the profile's codes fails both of those rows, because a limit has no code.

No published uor-addr holds every row. The [conformance workflow](../../.github/workflows/conformance.yml) runs the gate against an unreleased one: its `gate4` job builds uor-addr from one pinned UOR-Foundation/prism commit and must exit zero. Its `conformance` job runs this directory's tests against 0.3.0 and says nothing about the gate.

`test_raw_matrix` pins exactly these rows, so a fix and a new defect both fail it until the list is updated. A uor-addr binding that the test does not list must hold every row. uor-addr 0.3.0 reports one error kind, so the profile's error codes are checked for the reference and for a uor-addr binding with the profile entry point. Section 6 of the profile requires matching error codes, so the gate is not met while an implementation counted toward it is scored on refusal alone.

`GATE_PROFILE` in `raw_matrix.py` names the bound digest context. Passing `rfc8785-nfc` as the first argument scores the same rows against RFC 8785 with NFC and float admission, which is what uor-addr documents for its other JSON entry points. That run is a diagnostic. It always exits nonzero and cannot meet the gate. Member order, NFC and duplicate names have the same expectation in both.

`test_replay` pins the A1, genesis and manifest labels through both parsers from raw bytes. It also pins the label uor-addr 0.3.0 gives the C1 document, which reflects the code point order above. Moving the binding pin changes that label and needs a new fixture version.

### Conformance status register

[data/uor-conformance.yaml](data/uor-conformance.yaml) records the Gate 4 status of this suite as `conformance_status: red` or `green`. It is red. Green is a claim that every row held on the two implementations the file names, in the hosted run it links.

```sh
python -m project_hub_engine.tests.conformance_status
python -m unittest project_hub_engine.tests.test_conformance_status
```

The command runs the raw matrix and exits nonzero when the file says green and the matrix does not bear it out: the gate is not met, the named implementations are not the ones measured, the row count differs or the evidence is not a hosted run of this repository. Red needs no evidence. Moving the file to green is a reviewed change made after that run, not something the command does.
