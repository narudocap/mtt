# Installation

MTT is a set of Maude files and Python scripts: there is nothing to build for
`RPO` and the transformers. Clone the repository and run Maude on the files.

## Maude

| For | Maude |
|---|---|
| `RPO`, `ID-REMOVE`, `MB2OS`, `OS2U`, `UNRAVEL` | Maude 2026-11-23 (module transformers; SMT with Yices2 through `metaCheck`) |
| `SE-RPO` | the same Maude with Maude-SE's extension (`metaSmtCheck`, which returns models) |
| `POLY` | the same, with Yices2 built with MCSAT (nonlinear arithmetic) |

The Maudes with Maude-SE are built from the patches and scripts in
{src}`se-rpo/maude-se/`: `build-se.sh` and `build-se-mcsat.sh` (see its
`README`).

:::{important}
Always run Maude with `MAUDE_LIB` unset:

    env -u MAUDE_LIB /path/to/maude file.maude

If `MAUDE_LIB` points to another Maude's library, Maude loads that prelude and
the transformers fail (for instance with "undeclared sort ViewList").
:::

## Python

`poly.py`, `se-rpo.py` and `termination.py` need Python 3 with the package
`maude-se` (which brings Z3). `poly.py` can also use Yices with MCSAT and
cvc5. Each tool's folder has its own virtualenv, which is not in the
repository:

    cd poly && python3 -m venv .venv && .venv/bin/pip install maude-se
    cd se-rpo && python3 -m venv .venv && .venv/bin/pip install maude-se

`termination.py` runs with `poly/.venv`.

## External termination tools

Only for [`termination.py`](external.md):

AProVE
: `aprove.jar` (Java), release `master_2026_02_15` or later. AProVE calls
  Yices 1 (`yices -e`), which can no longer be downloaded; the driver puts a
  translating shim for Yices 2 first on AProVE's `PATH`.

MU-TERM
: the image of the Termination Competition, `raulgut/muterm-image:term-comp2025`,
  run with Docker (on macOS, Colima with Rosetta) by
  {src}`backends/muterm-local.sh`. Its authors recommend it: there have been
  no significant changes since.

The paths of `aprove.jar`, the shim and the MU-TERM image are at the top of
{src}`backends/termination.py` and {src}`backends/muterm-local.sh`.
