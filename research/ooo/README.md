![OOO research project banner](assets/readme-banner.webp)

# The OOO quadruple object in UOR

How can a mathematical model distinguish an object's underlying identity from the way it appears in a particular context? This is a question explored by Object-Oriented Ontology (OOO).

**This research exposition maps the four aspects of OOO to a proposed algebraic model in Universal Object Reference (UOR).** This repository is a mathematical and philosophical paper, **not a shipped software library or machine-verified proof**.

[Read the research](#read-the-research) · [Model overview](#model-overview) · [Evidence boundary](#evidence-boundary) · [Repository map](#repository-map) · [License](#license)

[![Research note](https://img.shields.io/badge/status-research%20note-718096)](ooo.tex) [![MIT license](https://img.shields.io/badge/license-MIT-718096)](LICENSE)

## Contents

- [Read the research](#read-the-research)
- [Model overview](#model-overview)
- [Evidence boundary](#evidence-boundary)
- [Repository map](#repository-map)
- [License](#license)

## Read the research

Begin with [`ooo.tex`](ooo.tex), the LaTeX research manuscript. [`docs/index.html`](docs/index.html) provides a browser-friendly presentation of the same topic. The HTML presentation loads external MathJax assets, so offline rendering may differ.

Begin with the quadruple-object definition and compare the four modeling roles below with the manuscript's assumptions. A successful reading pass identifies the proposed tuple and the distinction between the model and a verified mathematical result.

There is no software package to install. A [published PDF](https://github.com/UOR-Foundation/ooo/releases) is available in release history; it is not necessarily the current source revision. To render the source locally, use a LaTeX installation with the packages declared in `ooo.tex` and run the same two-pass compilation used by [the workflow](.github/workflows/latex.yml):

```bash
mkdir -p pdf_output
pdflatex -halt-on-error -interaction=nonstopmode -output-directory=pdf_output ooo.tex
pdflatex -halt-on-error -interaction=nonstopmode -output-directory=pdf_output ooo.tex
```

The expected result is a nonempty `pdf_output/ooo.pdf`; the commands write build artifacts, not proofs.

## Model overview

The manuscript studies a quadruple `(RO, SO, RQ, SQ)` in a unital *-algebra:

| Pole | Proposed modeling role |
| --- | --- |
| Real object (RO) | The withdrawn or comparatively invariant core |
| Sensual object (SO) | A context-dependent appearance |
| Real qualities (RQ) | Properties associated with the core |
| Sensual qualities (SQ) | Properties apparent in the particular context |

It explores idempotents, subalgebras, projections, and noncommutativity as *modeling choices*. Its propositions and examples should be evaluated against their mathematical assumptions and derivations.

## Evidence boundary

The repository contains a written mathematical argument and a human-readable HTML presentation. It does **not** include an independently checked Lean/Coq proof, executable mathematical test suite, or production implementation. The hosted workflow checks committed documents and links and compiles LaTeX when the change scope requires it. Those checks and historical PDF releases establish document handling and renderability, not independent mathematical acceptance. A theorem formatted in LaTeX is not equivalent to machine verification.

## Repository map

- [`ooo.tex`](ooo.tex): research paper
- [`docs/index.html`](docs/index.html): HTML rendering
- [`VERIFICATION.md`](VERIFICATION.md): actual CI and evidence boundaries
- [`LICENSE`](LICENSE): usage terms

## License

MIT, as recorded in [`LICENSE`](LICENSE).
