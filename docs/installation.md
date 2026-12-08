# Installation

MTT is a set of Maude files and Python scripts: there is nothing to build.
Clone the repository, install what the parts you want need (the table
below), tell MTT where the programs are, and check:

    git clone https://github.com/narudocap/mtt.git
    cd mtt
    cp mtt.env.example mtt.env        # then edit the paths in it
    python3 mtt.py --check

## What each part needs

| Part | Needs | Without it |
|---|---|---|
| `mtt.py`, `RPO[M]`, the transformers | Maude with module transformers; Python 3 | nothing runs |
| `POLY`, `POLY+RPO` (`poly.py`) | Python 3 with `maude-se` and `z3-solver` | `mtt.py` skips them |
| AProVE (`termination.py`) | Java, `aprove.jar`, Yices 2 | `mtt.py` uses MU-TERM only, or no external tool |
| MU-TERM (`termination.py`) | Docker (on macOS: Colima) and MU-TERM's image | `mtt.py` uses AProVE only, or no external tool |
| `SE-RPO[M]`, `POLY[M]` in Maude | a Maude built with Maude-SE | only their examples and `run-tests.sh --se` need it |

## Where MTT looks for the programs

Each setting is taken from the environment variable of that name, else from
the file `mtt.env` at the top of the repository (`KEY=VALUE` lines; it is
not in git: copy {src}`mtt.env.example`), else from the `PATH`:

| Setting | What | Default |
|---|---|---|
| `MAUDE` | Maude with module transformers | `maude` on the `PATH` |
| `MTT_PYTHON` | the Python with `maude-se` | `poly/.venv/bin/python`, if it exists |
| `JAVA` | Java, for AProVE | `java` on the `PATH` |
| `APROVE_JAR` | AProVE's `aprove.jar` | none: AProVE is not used |
| `YICES2` | Yices 2's `yices`, for AProVE | `yices` on the `PATH` |
| `DOCKER` | Docker, for MU-TERM | `docker` on the `PATH` |
| `MUTERM_IMAGE` | MU-TERM's image | `raulgut/muterm-image:term-comp2025` |
| `MAUDE_SE` | Maude with module transformers and Maude-SE | none |

`python3 mtt.py --check` prints what it finds, with versions, and which
external tools can run.

:::{important}
MTT runs Maude with `MAUDE_LIB` unset, and so should you when you run Maude
on MTT's files yourself:

    env -u MAUDE_LIB /path/to/maude file.maude

If `MAUDE_LIB` points to another Maude's library, Maude loads that prelude and
the transformers fail (for instance with "undeclared sort ViewList").
:::

## Maude

MTT's transformers are Maude **module transformers** (`make M' is RPO[M]
endm`). They are not in a Maude release yet: MTT needs a development build
of Maude that has them. The RPO search also needs that Maude's SMT support
with Yices 2 (`metaCheck`), which the builds for macOS and Linux include.

`SE-RPO[M]` and `POLY[M]` in Maude also need Maude-SE's `metaSmtCheck`,
which returns models. No Maude has both; {src}`se-rpo/maude-se/` has the
patches and scripts that build one (`build-se.sh`; `build-se-mcsat.sh` also
links Yices with MCSAT, for the nonlinear arithmetic of `POLY[M]`). Only the
examples of `SE-RPO[M]` and `POLY[M]` and `run-tests.sh --se` need it:
`mtt.py`, `poly.py` and `se-rpo.py` do their solving in Python.

## Python

Python 3 runs `mtt.py`, `termination.py` and the checks;
`poly.py` and `se-rpo.py` also need the packages
[`maude-se`](https://github.com/maude-se/maude-se) and `z3-solver` (Z3's
Python bindings; `maude-se` does not install them). Make a virtualenv in
`poly/`, where `mtt.py` looks for it:

    python3 -m venv poly/.venv
    poly/.venv/bin/pip install maude-se z3-solver

`poly.py --solver yices` also needs the `yices` package with a `libyices`
built with MCSAT, and `--solver cvc5` the `cvc5` package; the default, Z3,
needs neither. `se-rpo.py` runs with the same Python (or its own
`se-rpo/.venv`).

## AProVE

[AProVE](https://aprove.informatik.rwth-aachen.de/) is a Java program,
distributed as one file, `aprove.jar`, in the
[releases of aprove-developers/aprove-releases](https://github.com/aprove-developers/aprove-releases/releases).
Download it anywhere and set `APROVE_JAR` to its path; it does not need to
be on the `PATH` (MTT runs `java -jar $APROVE_JAR`). It needs Java 11 or
later.

AProVE calls an SMT solver, Yices 1, as `yices -e FILE`. Yices 1 can no
longer be downloaded, so MTT puts a translating shim,
{src}`backends/yices1-shim/yices`, first on AProVE's `PATH`: it runs Yices 2
(`YICES2`, or the `yices` on the `PATH`) on the problem, in Yices 1's
language, and gives back Yices 1's answer. Install Yices 2 from
[yices.csl.sri.com](https://yices.csl.sri.com/) or a package manager
(`brew install SRI-CSL/sri-csl/yices2`, `apt install yices2`). Without Yices,
AProVE still runs, with its own solvers, and proves less.

## MU-TERM

MU-TERM runs in the Docker image of the Termination Competition,
`raulgut/muterm-image:term-comp2025` (MU-TERM for Linux x86-64; it prints
"version 5.0"), which its authors recommend: there have been no significant
changes since. {src}`backends/muterm-local.sh` runs it:

    docker pull raulgut/muterm-image:term-comp2025

On Linux, Docker must be running. On macOS (also on Apple silicon, through
Rosetta), install [Colima](https://github.com/abiosoft/colima) and Docker's
command line (`brew install colima docker`): `muterm-local.sh` starts Colima
when it is not running. The image is also archived on Zenodo (record
22045719), as a file for `docker load -i`.

`--tools muterm-web` sends the problem to MU-TERM's web server instead; it
is never used unless asked for.

## Versions checked

MTT 2.0 has been run and tested with these versions; others may work.

| Program | Version |
|---|---|
| Maude with module transformers | development build of 2026-11-23 (`maude --version`: `git-a47ee0`), macOS arm64 |
| Maude with Maude-SE | `alpha166+se`, built with {src}`se-rpo/maude-se/` (Maude-SE 0.0.4) |
| Python | 3.12.12 |
| `maude-se` / `z3-solver` | 0.0.4 / 4.13.0.0 and 5.5.0.0 (also `yices` 1.1.6, `cvc5` 1.4.0 for `poly.py --solver`) |
| AProVE | release `master_2026_02_15`, on OpenJDK 23.0.1 |
| Yices 2 | 2.7.0 (for the shim) |
| MU-TERM | image `raulgut/muterm-image:term-comp2025` (MU-TERM 5.0) |
| Docker / Colima | 29.10.1 / 0.10.3 (macOS, Apple silicon) |
