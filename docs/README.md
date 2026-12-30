# Documentation and architecture register

Normative UOR framework wiki and ontology implementation. Preserve the wiki's conceptual authority, spec/ source and generated-output boundaries. Do not claim downstream conformance from a local check.

- [spec](../spec): Ontology source.
- [codegen](../codegen): Code generation.
- [foundation](../foundation): Generated Rust architecture.
- [uor-foundation-sdk](../uor-foundation-sdk): SDK implementation.
- [uor-foundation-verify](../uor-foundation-verify): Verification implementation.
- [conformance](../conformance): Conformance validators.
- [docs/DEVELOPER_REFERENCE.md](../docs/DEVELOPER_REFERENCE.md): Technical reference.
- [CLAUDE.md](../CLAUDE.md): Existing technical instructions.
- [RELEASING.md](../RELEASING.md): Release obligations.
- [Governance](../GOVERNANCE.md): applicable authority.
- [Maintainer evidence](../MAINTAINERS.md): existing role evidence.
- [Verification](../VERIFICATION.md): qualification boundaries.

## Repository implementation boundaries

- [Repository architecture and source boundaries](architecture/repository-boundaries.md).

## Embedded architecture registers

These are existing component entrypoints and retain their own local verification scope. They do not inherit root qualification.

- [profiles/uor-jcs-nfc/ARCHITECTURE_INDEX.md](../profiles/uor-jcs-nfc/ARCHITECTURE_INDEX.md)
- [research/f1/ARCHITECTURE_INDEX.md](../research/f1/ARCHITECTURE_INDEX.md)
- [research/ooo/ARCHITECTURE_INDEX.md](../research/ooo/ARCHITECTURE_INDEX.md)
