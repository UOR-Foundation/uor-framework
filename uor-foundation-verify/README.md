# uor-foundation-verify

Trace-replay verifier for the UOR Foundation.

This crate consumes a `Trace` produced by
`uor_foundation::enforcement::Derivation::replay()` and re-derives a
`Certified<GroundingCertificate>` by validating the trace's structure and
carrying its content fingerprint through — **without** invoking a hash
function or the decision procedures the original pipeline ran. The replay is a deterministic pure function of the
input trace: the same trace produces a bit-identical certificate.

## Use

```rust,no_run
use uor_foundation::enforcement::Derivation;
use uor_foundation_verify::verify_trace;

# fn example(derivation: &Derivation) {
let trace = derivation.replay();
let certified = verify_trace(&trace).expect("trace verifies");
let witt_bits = certified.certificate().witt_bits();
# let _ = witt_bits;
# }
```

## Public API

The crate's public surface is intentionally small:

- `verify_trace(&Trace) -> Result<Certified<GroundingCertificate>, ReplayError>`
- `ReplayError` — enum of the four rejection modes of `verify_trace` (empty
  trace, out-of-order event, zero target, non-contiguous steps) plus
  `CapacityExceeded`, which only `Trace::try_from_events` returns
- Re-exports from the foundation, among them `Certified`,
  `GroundingCertificate`, `Trace`, `TraceEvent`, `ContentAddress`,
  `HostBounds` and `certify_from_trace`, so downstream can import them under
  short paths.

The foundation owns the certificate-construction boundary; this crate is a
thin façade over `uor_foundation::enforcement::replay::certify_from_trace`.

## Feature flags

- `default = []` — strictly `#![no_std]`. No `alloc`, no `std`.
- `serde` — enables optional serde integration on the underlying
  foundation types (implies `alloc`).

## Stability

Carries the same version number as `uor-foundation`, and the two crates must
be used in lockstep. Use this crate from this
workspace.

## License

MIT
