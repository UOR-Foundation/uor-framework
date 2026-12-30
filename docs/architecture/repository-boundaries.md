# Framework source, generation and conformance

Status: implemented

Source inventory observed at `18f109fcbb98ed5fb49f960524861ff76d3e5807`. This status describes existing source boundaries, not a new design approval, claim of correctness or qualification.

The ontology source and generators precede generated code. SDK and verification crates consume the framework surfaces; conformance and release evidence are independent of source presence. Wiki semantics remain authoritative.

| Boundary | Existing owning source |
| --- | --- |
| Ontology definition | [spec](../../spec) |
| Generation paths | [codegen](../../codegen), [lean-codegen](../../lean-codegen) |
| Generated Rust foundation | [foundation](../../foundation) |
| Consumer SDK and verification | [uor-foundation-sdk](../../uor-foundation-sdk), [uor-foundation-verify](../../uor-foundation-verify) |
| Conformance and developer reference | [conformance](../../conformance), [docs/DEVELOPER_REFERENCE.md](../DEVELOPER_REFERENCE.md) |
| Release control | [RELEASING.md](../../RELEASING.md) |

Follow the existing [verification map](../../VERIFICATION.md) and [repository governance](../../GOVERNANCE.md). Record exact-revision tests separately; this page does not change product gates.
