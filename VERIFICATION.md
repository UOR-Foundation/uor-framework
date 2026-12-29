# Repository verification

Preserve the existing [technical instructions](CLAUDE.md), [CI workflow](.github/workflows/ci.yml), and [release process](RELEASING.md). The current CI job names include:

- Classify changes and check public README
- Build, Test, and Conform
- Foundation CI verdict
- Deploy to GitHub Pages

The existing exact-diff classifier may skip heavy source verification only for its accepted allowlist. The governance rollout does not widen that allowlist. CI generation checks, no_std/alloc configurations, conformance and release checks remain applicable. Record actual revision, job identity and results; skipped work is not a pass. The integrated committed-document guard verifies structural hygiene, not semantic compliance or product assurance. Do not fabricate approvals, Qortara events or publication.

The [Project Hub checks](tools/project-hub-engine/README.md#local-checks) cover the isolated Python snapshot tool. The [conformance workflow](.github/workflows/conformance.yml) runs their tests, and its `gate4` job scores the raw matrix on two implementations against the uor-addr commit pinned there. Peer comparisons check predictions, including known disagreements. They do not establish standards compliance or replace framework checks.
