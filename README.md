# MTT 2.0 — the Maude Termination Tool

MTT proves that the equations of a Maude functional module terminate. Version
2.0 is a reimplementation of the ideas of [MTT 1.5](http://www.lcc.uma.es/~duran/MTT/)
(Durán, Lucas, Meseguer, IJCAR 2008) as Maude **module transformers**, plus two
Python drivers. Where MTT 1.5 only transformed the module and asked an external
tool, MTT 2.0 first tries to *find* an order itself, and writes it into the
module:

| Tool | What it gives | Who can use the result |
|---|---|---|
| `RPO[M]` | a recursive path ordering, as `rpo N` and `metadata "lex (...)"` attributes | NuITP (`check rpo`), as it is |
| `SE-RPO[M]`, `se-rpo.py` | the same, with the order of the SMT solver's model (Maude-SE) | NuITP |
| `POLY[M]`, `poly.py` | a polynomial interpretation, as `metadata "a1 ... an a0"` attributes; `POLY+RPO`: interpretations, then an RPO | MTA (`check-poly`), for linear ones |
| `termination.py` | AProVE's or MU-TERM's answer and proof, after the transformations the module needs (`ID-REMOVE`, `MB2OS`, `OS2U`, `UNRAVEL`) | — (a `YES` proves termination) |

All of them handle order-sorted modules with memberships, conditional
equations (also with matching conditions) and associativity, commutativity
and identity axioms. Out of scope: `owise` equations and built-in operators
with arguments.

## Quick start

```
cd examples/rpo
env -u MAUDE_LIB /Users/duran/Maude/2026-11-23/maude even-odd.maude
```
gives `EVEN-ODD` with an `rpo` attribute on every operator: the proof.

```
cd backends
../poly/.venv/bin/python termination.py ../examples/external/swap-ren.maude SWAP-REN
```
asks AProVE about a module that no RPO and no polynomial proves (`answer: YES`).

Always run Maude with `MAUDE_LIB` unset (`env -u MAUDE_LIB ...`): otherwise
Maude may load another prelude and the transformers fail.

## Requirements

| For | Needs |
|---|---|
| `RPO`, `ID-REMOVE`, `MB2OS`, `OS2U`, `UNRAVEL` | Maude 2026-11-23 (module transformers; Yices2 through `metaCheck`) |
| `SE-RPO` | that Maude with Maude-SE's extension (`metaSmtCheck`): build it from `se-rpo/maude-se/` |
| `POLY` | the same, with Yices2 built with MCSAT (nonlinear arithmetic) |
| `poly.py`, `se-rpo.py`, `termination.py` | Python 3 with `maude-se` (Z3; `poly/.venv` also has Yices with MCSAT and cvc5) |
| `termination.py` | AProVE (Java, with the Yices 1 shim) and/or MU-TERM (Docker/Colima, image `raulgut/muterm-image:term-comp2025`) |

## Layout

| Path | What |
|---|---|
| `rpo.maude` | `RPO[M]` (with `unravel.maude`, `mb2os.maude`) |
| `unravel.maude`, `mb2os.maude`, `os2u.maude`, `id-remove.maude` | the transformers of MTT's route: conditions, memberships, sorts, identities |
| `se-rpo/` | `SE-RPO[M]`, `se-rpo.py`, and the patches to build Maude with Maude-SE |
| `poly/` | `POLY[M]`, `poly.py` (also `POLY+RPO`) |
| `backends/` | `termination.py` (AProVE, MU-TERM), `tpdb.maude`, `muterm-local.sh` |
| `examples/` | one example per tool |
| `*-test/`, `run-tests.sh` | the tests: `./run-tests.sh` (stock Maude), `./run-tests.sh --se` (also POLY and SE-RPO) |
| `docs/` | the user documentation (Sphinx): `docs/README.md` says how to build it |
| `oldies/` | earlier versions of the transformers |
| `legacy/` | MTT 1.5 (Full Maude) |

## Documentation

The user documentation, with how to run each tool, its options, its outputs
and the examples, is in `docs/` (build it with `docs/build.sh`, open
`docs/_build/html/index.html`). The report on how the tools work, and the
experiments on the TPDB, are in the repository `mtt-docs`.
