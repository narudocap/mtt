# MTT 2.0 — the Maude Termination Tool

MTT proves that the equations of a Maude functional module terminate. Version
2.0 is a reimplementation of the ideas of [MTT 1.5](http://www.lcc.uma.es/~duran/MTT/)
(Durán, Lucas, Meseguer, IJCAR 2008) as Maude **module transformers**, with
Python drivers and one entry point, `mtt.py`. Where MTT 1.5 only transformed
the module and asked an external tool, MTT 2.0 first tries to *find* an order
itself, and writes it into the module:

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

## Installing and running it

1. Get a Maude with module transformers (see Requirements below), and
   Python 3.
2. Clone this repository; nothing needs building.
3. For `POLY` and `POLY+RPO`:
   `python3 -m venv poly/.venv && poly/.venv/bin/pip install maude-se z3-solver`.
4. For the external tools, optionally: AProVE (`aprove.jar`, Java, Yices 2)
   and MU-TERM (Docker). `docs/installation.md` says where to get them.
5. Say where the programs are: `cp mtt.env.example mtt.env`, and edit it
   (at least `MAUDE`; `APROVE_JAR` for AProVE). Environment variables of the
   same names work too, and programs on the `PATH` are found by themselves.
6. Check, and run:

```
python3 mtt.py --check              # what is found, with versions
python3 mtt.py examples/rpo/even-odd.maude EVEN-ODD
./run-tests.sh                      # the test suites (Maude only)
```

`mtt.py` is the entry point: it checks that the module is in scope, then
tries `RPO`, `POLY`, `POLY+RPO` and the external tools, in that order, with
the transformations each needs, and stops at the first proof:

```
MTT 2.0: EVEN-ODD in examples/rpo/even-odd.maude
  scope     ok             4 equations, no memberships, no identities, no assoc/comm (0.2 s)
  rpo       proved         every equation decreases in the RPO written into EVEN-ODD-RPO (0.1 s)
answer: YES: the equations of EVEN-ODD terminate (proved by rpo)
```

Options: `--methods`, `--timeout`, `--tools`, `--all`, `--out DIR` (the
proofs), `--json`, `-v`; see `docs/mtt.md`. Each tool can also be run by
itself (see the documentation). When you run Maude yourself on MTT's files,
run it with `MAUDE_LIB` unset (`env -u MAUDE_LIB maude ...`): otherwise Maude
may load another prelude and the transformers fail.

## Requirements

| For | Needs |
|---|---|
| `mtt.py`, `RPO`, `ID-REMOVE`, `MB2OS`, `OS2U`, `UNRAVEL` | Python 3; a Maude with module transformers (a development build: checked with that of 2026-11-23) |
| `POLY`, `POLY+RPO` (`poly.py`), `se-rpo.py` | Python 3 with `maude-se` (`python3 -m venv poly/.venv && poly/.venv/bin/pip install maude-se z3-solver`) |
| AProVE | Java and `aprove.jar` (release `master_2026_02_15` from aprove-developers/aprove-releases on GitHub), set in `APROVE_JAR`; Yices 2 for its SMT problems |
| MU-TERM | Docker (on macOS, Colima) and the image `raulgut/muterm-image:term-comp2025` |
| `SE-RPO[M]`, `POLY[M]` in Maude | a Maude with Maude-SE: build it from `se-rpo/maude-se/` |

Where the programs are: environment variables, else `mtt.env`, else the
`PATH` (see `mttenv.py`). `docs/installation.md` says where to get each one
and which versions have been checked.

## Layout

| Path | What |
|---|---|
| `mtt.py` | the entry point: the whole chain, with checks and one form of output |
| `mttenv.py`, `mtt.env.example` | where the programs are (copy to `mtt.env`, not in git) |
| `rpo.maude` | `RPO[M]` (with `unravel.maude`, `mb2os.maude`) |
| `unravel.maude`, `mb2os.maude`, `os2u.maude`, `id-remove.maude` | the transformers of MTT's route: conditions, memberships, sorts, identities |
| `se-rpo/` | `SE-RPO[M]`, `se-rpo.py`, and the patches to build Maude with Maude-SE |
| `poly/` | `POLY[M]`, `poly.py` (also `POLY+RPO`) |
| `backends/` | `termination.py` (AProVE, MU-TERM), `tpdb.maude`, `muterm-local.sh`, the Yices 1 shim for AProVE |
| `examples/` | one example per tool |
| `*-test/`, `run-tests.sh` | the tests: `./run-tests.sh` (stock Maude), `./run-tests.sh --se` (also POLY and SE-RPO) |
| `docs/` | the user documentation (Sphinx): `docs/README.md` says how to build it |
| `oldies/` | old versions, kept for reference: MTT 1.5 (`oldies/mtt-1.5/`, Full Maude) and earlier versions of the transformers |

## Documentation

The user documentation, with how to run each tool, its options, its outputs
and the examples, is in `docs/`, as Markdown pages: start with
`docs/installation.md`, `docs/getting-started.md` and `docs/mtt.md`. To read
it as HTML, build it with `docs/build.sh` and open
`docs/_build/html/index.html`.
