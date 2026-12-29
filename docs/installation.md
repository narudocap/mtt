# Installation

MTT is a set of Maude files and a Python program: there is nothing to build.
Clone the repository, install what the parts you want need (the table
below), tell MTT where the programs are, and check:

    git clone https://github.com/narudocap/mtt.git
    cd mtt
    cp mtt.env.example mtt.env        # then edit the paths in it
    python3 mtt.py --check

## What each part needs

| Part | Needs | Without it |
|---|---|---|
| `mtt.py`, the transformers | Maude with module transformers; Python 3 (no packages) | nothing runs |
| AProVE | Java, `aprove.jar`; Yices 2 optional (it proves more with it) | not used |
| MU-TERM | its binary (Linux x86-64), or Docker (on macOS: Colima) and MU-TERM's image | not used |
| NaTT | its binary and Z3, or Docker (on macOS: Colima) and NaTT's image, built locally | not used |

The termination tools are optional: install as many as you like, and
`mtt.py` uses those it finds, with nothing else to set (`--tools` restricts
it to some of them). At least one is needed; with more, more is proved.
Without any, `mtt.py` stops and says so.

## Where MTT looks for the programs

Each setting is taken from the environment variable of that name, else from
the file `mtt.env` at the top of the repository (`KEY=VALUE` lines; it is
not in git: copy {src}`mtt.env.example`), else from the `PATH`:

| Setting | What | Default |
|---|---|---|
| `MAUDE` | Maude with module transformers | `maude` on the `PATH` |
| `JAVA` | Java, for AProVE | `java` on the `PATH` |
| `APROVE_JAR` | AProVE's `aprove.jar` | none: AProVE is not used |
| `YICES2` | Yices 2's `yices`, for AProVE | `yices` on the `PATH` |
| `MUTERM` | MU-TERM's binary, run directly | `muterm` on the `PATH`; none: in Docker |
| `NATT` | NaTT's binary (`NaTT.exe`), run directly, with `z3` on the `PATH` | `NaTT` or `NaTT.exe` on the `PATH`; none: in Docker |
| `DOCKER` | Docker, for MU-TERM and NaTT when they are not installed | `docker` on the `PATH` |
| `MUTERM_IMAGE` | MU-TERM's image | `raulgut/muterm-image:term-comp2025` |
| `NATT_IMAGE` | NaTT's image | `natt:local` |

`python3 mtt.py --check` prints what it finds, with versions, and, for each
termination tool, whether it can run and, if not, what is missing.

:::{important}
MTT runs Maude with `MAUDE_LIB` unset, and so should you when you run Maude
on MTT's files yourself:

    env -u MAUDE_LIB /path/to/maude file.maude

If `MAUDE_LIB` points to another Maude's library, Maude loads that prelude and
the transformers fail (for instance with "undeclared sort ViewList").
:::

## Maude

MTT's transformers are Maude **module transformers** (`make M' is T[M]
endm`). They are not in Maude's numbered releases (3.5.1 and earlier), but in
its alpha versions from alpha 165 on. MTT is checked with **alpha 167**,
from [github.com/maude-lang/Maude/releases/tag/Alpha167](https://github.com/maude-lang/Maude/releases/tag/Alpha167),
with builds for Linux x86-64 and macOS (Apple silicon and Intel). Each zip
holds `maude` and its library (`prelude.maude`, ...), to be kept in one
folder; set `MAUDE` to the path of `maude` in it. The README's installation
steps show the commands.

## Python

Python 3 (3.8 or later) runs `mtt.py`; it needs no packages.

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

In Docker, its engine must be running; `mtt.py --check` says so when it
does not answer. On macOS (also on Apple silicon, through
Rosetta), install [Colima](https://github.com/abiosoft/colima) and Docker's
command line (`brew install colima docker`): `muterm-local.sh` starts Colima
when it is not running. The image is also archived on Zenodo (record
22045719), as a file for `docker load -i`; it loads as
`termcomp/2025_muterm-image:term-comp2025`, so either tag it with the
default name or set `MUTERM_IMAGE` to it:

    docker load -i FILE
    docker tag termcomp/2025_muterm-image:term-comp2025 raulgut/muterm-image:term-comp2025

On Linux (x86-64), MU-TERM can also run without Docker. It needs the
programs next to it in the image's folder `/app` (`timelimit`, `nlsol`,
`yices`, `barcelogicNIA`, ...), which it calls as `./timelimit`, ...: copy
the whole folder, not only the binary,

    id=$(docker create raulgut/muterm-image:term-comp2025)
    docker cp "$id":/app ~/muterm
    docker rm "$id"
    rm ~/muterm/muterm.sif            # 700 MB, not used

and set `MUTERM` to `~/muterm/muterm` (or link it on the `PATH` as
`muterm`). {src}`backends/muterm-local.sh` runs MU-TERM in a fresh
directory of links to that folder, since MU-TERM also writes its scratch
files in the current directory.

MU-TERM's reader of Maude/OBJ syntax fails on every module, with or without
equations (`Missing field in record construction trsEquations`), in this
image and in older builds; `mtt.py` always gives it TPDB problems.

## NaTT

[NaTT](https://github.com/AkihisaYamada/NaTT) (Nagoya Termination Tool) runs
in a small image built from its sources, for the host's architecture
(native on Apple silicon), with Z3:

    backends/natt-docker/build.sh

{src}`backends/natt-local.sh` runs it, under Docker as MU-TERM (Colima on
macOS). NaTT can also run without Docker: compile it from its sources
(`make` gives `bin/NaTT.exe`; it needs OCaml with `ocamlfind`, `ocamlgraph`,
`re` and `xml-light`, as in {src}`backends/natt-docker/Dockerfile`), put Z3's
`z3` on the `PATH`, and set `NATT` to `NaTT.exe` (or put it on the `PATH` as
`NaTT` or `NaTT.exe`). NaTT reads no text format: {src}`backends/trs2xtc.py` converts the TPDB
problem to XTC, the TPDB's XML format. `mtt.py` gives NaTT the problems without conditions under full
rewriting, AC and C axioms included.

## Versions checked

MTT 2.0 has been run and tested with these versions; others may work.

| Program | Version |
|---|---|
| Maude with module transformers | alpha 167 (`maude --version`: `alpha167`), macOS arm64; earlier, the development build of 2026-11-23 (`git-a47ee0`) |
| Python | 3.12.12 |
| AProVE | release `master_2026_02_15`, on OpenJDK 23.0.1 |
| Yices 2 | 2.7.0 (for the shim) |
| MU-TERM | image `raulgut/muterm-image:term-comp2025` (MU-TERM 5.0) |
| NaTT | 2.2, commit `eed88db` (2026-10-08), with Z3 from Debian 12 |
| Docker / Colima | 29.10.1 / 0.10.3 (macOS, Apple silicon) |
