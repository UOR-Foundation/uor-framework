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
