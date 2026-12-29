# cargo-uor

`cargo uor` — UOR Foundation tooling. Three subcommands: `check`, `inspect`, `explain`.

## Installation

From the workspace root:

```sh
cargo install --path cargo-uor
```

## Usage

### `cargo uor explain <iri>`

Look up the `rdfs:comment` for an ontology IRI. Accepts both prefixed and full forms.

```sh
$ cargo uor explain reduction:GroundingFailure
GroundingFailure — https://uor.foundation/reduction/GroundingFailure

A failure reason indicating that the morphism:GroundingMap could not produce
a ring image for the input.

$ cargo uor explain https://uor.foundation/cert/InhabitanceCertificate
InhabitanceCertificate — https://uor.foundation/cert/InhabitanceCertificate

A ComputationCertificate verdict primitive that decides carrier non-emptiness
on a type:ConstrainedType. ...
```

### `cargo uor inspect <unit>`

Look up an ontology class by its local name and print its IRI, its comment and
three const accessors derived from the ontology: `GS_7_SATURATION_COST_ESTIMATE`,
`OA_5_LEVEL_CROSSINGS` and `BUDGET_SOLVENCY_MINIMUM`. `--at-level` sets the target
Witt level (`W8`, `W16`, `W24`, `W32`; default `W32`).

```sh
$ cargo uor inspect ConstrainedType --at-level W32
```

### `cargo uor check`

Count the `uor_ground!` invocations under a target crate's `src/`, then run
`cargo check` on that crate so that any invocation that fails the pipeline
surfaces as a compile error.

```sh
$ cargo uor check ./src
```
