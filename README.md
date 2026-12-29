# MTT 2.0 — the Maude Termination Tool

MTT proves that the equations of a Maude module terminate, and, for a system
module, with `--all`, its equations and rules together. Version 2.0 rebuilds
[MTT 1.5](https://maude.lcc.uma.es/MTT/) (Durán, Lucas, Meseguer, IJCAR
2008): the module is taken, by transformations that preserve termination
downwards, to rewrite systems in the format of the Termination Problems
Database (TPDB), which the termination tools AProVE, MU-TERM and NaTT prove (any of them, as installed). The
transformations are Maude **module transformers**, and where MTT 1.5 followed
one path of transformations, chosen by the user, MTT 2.0 builds every path
that applies to the module and runs the tools on all of them in parallel: the
first `YES` wins.

It handles order-sorted functional and system modules with memberships,
conditional equations and rules (also with matching and rewrite conditions),
associativity, commutativity and identity axioms, `owise` equations, the
evaluation strategies `strat` and `frozen`, and `BOOL`'s polymorphic
built-ins (`if_then_else_fi`, `_==_`, `_=/=_`). Out of scope: modules
with other built-in operators with arguments, declared or imported, used
or not (those of `NAT`, `INT`, `STRING`, ...), operators with the `iter`
attribute (mainly `NAT`'s `s_`), and statements whose left side is a
variable.

The full user documentation is at <https://narudocap.github.io/mtt/> (see
[Documentation](#documentation) to build it locally).

## Background

- **Maude** ([maude.cs.illinois.edu](https://maude.cs.illinois.edu/)) is a
  language based on rewriting logic. A functional module (`fmod ... endfm`)
  declares sorts, operators and equations; a system module (`mod ... endm`)
  also has rules. Maude computes by applying equations (and rules) from left
  to right until none applies.
- A module **terminates** if this process stops for every term. Termination
  is undecidable, so a tool answers `YES`, `NO`, or neither.
- **Termination tools** (AProVE, MU-TERM, NaTT) prove termination of term
  rewriting systems in the TPDB format, with no notion of Maude's sorts,
  memberships, conditions or attributes.
- **MTT** transforms the module into such rewrite systems, so that their
  termination implies the module's, and runs the tools on them. It needs
  Maude, Python 3, and at least one of the three tools.

## Installing it

MTT runs on macOS (Apple silicon or Intel) and on Linux x86-64; it has been
tested on macOS on Apple silicon. On Windows, WSL 2 with Ubuntu and the
Linux steps should work (not tested). There is no Maude binary for Linux on
ARM.

### 1. Some auxiliary tools: git, Python 3 (3.8 or later), unzip, curl

- macOS: `xcode-select --install` (Apple's command-line tools). The optional
  programs below are installed with [Homebrew](https://brew.sh/).
- Debian, Ubuntu: `sudo apt install git python3 unzip curl` (Fedora:
  `sudo dnf install git python3 unzip curl`).

MTT needs no Python packages.

### 2. Maude alpha 167

MTT's transformations are Maude **module transformers**, which are not in
Maude's numbered releases (3.5.1 and earlier) but in its alpha versions from
alpha 165 on. MTT 2.0 is tested with **Maude alpha 167**, from
[github.com/maude-lang/Maude/releases/tag/Alpha167](https://github.com/maude-lang/Maude/releases/tag/Alpha167). 

You can follow the instructions there to install Maude. If you prefer command-line instructions:

```
mkdir -p ~/maude-alpha167 && cd ~/maude-alpha167
curl -LO https://github.com/maude-lang/Maude/releases/download/Alpha167/Maude-alpha167-linux-x86_64.zip
unzip Maude-alpha167-linux-x86_64.zip && chmod +x maude
env -u MAUDE_LIB ./maude --version       # alpha167
```

On macOS, a zip downloaded with a browser leaves `maude` quarantined
("cannot be verified"): `xattr -d com.apple.quarantine maude`.

**`MAUDE_LIB`.** If set, Maude takes its library from the folder it names
instead of the one next to the program. If it points to another Maude's
library, alpha 167 loads the wrong prelude and the transformers fail (e.g.
`undeclared sort ViewList`). MTT runs Maude with `MAUDE_LIB` unset; do the
same (`env -u MAUDE_LIB maude ...`) when you run Maude on MTT's files.

### 3. MTT

Nothing needs building:

```
git clone https://github.com/narudocap/mtt.git
cd mtt
```

The commands below are run in this folder.

### 4. The termination tools (at least one)

MTT runs every tool it finds, in parallel, and takes the first proof; each
additional tool proves some more modules. AProVE is the simplest to install
(only Java) and proves the most. MU-TERM and NaTT run directly when they are
installed (their binaries in `MUTERM` and `NATT`, or on the `PATH`; NaTT
with `z3` on the `PATH`), which is possible on Linux; otherwise in Docker
containers, which needs Docker installed and its engine running.

**AProVE** ([aprove.informatik.rwth-aachen.de](https://aprove.informatik.rwth-aachen.de/))
is a single file, `aprove.jar`, run with Java 11 or later; with Yices 2
it proves more.

1. Java: `brew install openjdk` on macOS (not put on the `PATH`: its path,
   `/opt/homebrew/opt/openjdk/bin/java`, or `/usr/local/opt/openjdk/bin/java`
   on Intel, goes in `JAVA` in step 5); `sudo apt install default-jre` on
   Debian/Ubuntu.
2. `aprove.jar`, release `master_2026_02_15` (the one tested), from
   [aprove-developers/aprove-releases](https://github.com/aprove-developers/aprove-releases/releases):

   ```
   mkdir -p ~/aprove
   curl -L -o ~/aprove/aprove.jar https://github.com/aprove-developers/aprove-releases/releases/download/master_2026_02_15/aprove.jar
   ```
3. Yices 2 (optional): `brew install SRI-CSL/sri-csl/yices2` on macOS;
   `sudo apt install yices2` where the distribution has it, otherwise from
   [yices.csl.sri.com](https://yices.csl.sri.com/). AProVE calls Yices 1,
   no longer available; MTT's shim `backends/yices1-shim/yices` runs Yices
   2 in its place.

**MU-TERM and NaTT installed**, on Linux, without Docker: MU-TERM's folder
(Linux x86-64), the folder `/app` of its image, copied whole, since MU-TERM
calls the programs next to it (see
[docs/installation.md](docs/installation.md#mu-term)), and NaTT compiled from
[its sources](https://github.com/AkihisaYamada/NaTT) (`make` gives
`bin/NaTT.exe`) with [Z3](https://github.com/Z3Prover/z3) on the `PATH`. Set
`MUTERM` (its `muterm`) and `NATT` to them in step 5 (or put them on the `PATH` as
`muterm`, and `NaTT` or `NaTT.exe`). Then the rest of this step is not
needed.

**Docker**, for MU-TERM and NaTT when they are not installed:

- macOS, with [Colima](https://github.com/abiosoft/colima) as the virtual
  machine:

  ```
  brew install colima docker
  softwareupdate --install-rosetta --agree-to-license   # Apple silicon: MU-TERM is x86-64
  colima start --vm-type vz --vz-rosetta --cpus 4 --memory 6
  docker run --rm hello-world
  ```

  MTT starts Colima itself when it is not running.
- Debian, Ubuntu: `sudo apt install docker.io`, and
  `sudo usermod -aG docker $USER` (effective at the next login) to run
  `docker` without `sudo`; check with `docker run --rm hello-world`. Other
  distributions: [docs.docker.com/engine/install](https://docs.docker.com/engine/install/).

**MU-TERM**: the image of the Termination Competition 2025 (1.3 GB):

```
docker pull raulgut/muterm-image:term-comp2025
```

Without access to Docker Hub, the copy on Zenodo (record 22045719) loads,
with `docker load -i`, as `termcomp/2025_muterm-image:term-comp2025`:
`docker tag` it as `raulgut/muterm-image:term-comp2025`, or set
`MUTERM_IMAGE` to that name.

**NaTT**: an image built from [NaTT](https://github.com/AkihisaYamada/NaTT)'s
sources (a few minutes; on macOS, with Colima running):

```
backends/natt-docker/build.sh
```

### 5. Where the programs are

Each program is taken from the environment variable of its name, else from
the file `mtt.env` in this folder, else from the `PATH` (`maude`, `java`,
`yices`, `docker`). Copy the example file and edit it as corresponds:

```
cp mtt.env.example mtt.env
```

The `MAUDE` environment variable is needed unless alpha 167's `maude` is on the `PATH`, and the same for 
`APROVE_JAR` for AProVE. On macOS, Apple silicon, with the installation
above:

```
MAUDE=~/maude-alpha167/maude
APROVE_JAR=~/aprove/aprove.jar
JAVA=/opt/homebrew/opt/openjdk/bin/java
```

On Linux, the first two lines suffice. The other settings (`YICES2`,
`MUTERM`, `NATT`, `DOCKER`, `MUTERM_IMAGE`, `NATT_IMAGE`) are listed in
`mtt.env.example`.

### 6. Check

```
python3 mtt.py --check
```

prints each program found, with its path and version, and which tools can
run:

```
ok MAUDE           /Users/yourname/maude-alpha167/maude (version alpha167)
ok JAVA            /opt/homebrew/opt/openjdk/bin/java (openjdk version "23.0.1" 2024-10-15)
ok APROVE_JAR      /Users/yourname/aprove/aprove.jar
ok YICES2          /opt/homebrew/bin/yices (Yices 2.7.0)
ok DOCKER          /opt/homebrew/bin/docker (Docker version 29.10.1, build c48360f51c)
ok AProVE          available (/Users/yourname/aprove/aprove.jar)
ok MU-TERM         available (in Docker, image raulgut/muterm-image:term-comp2025)
ok NaTT            available (in Docker, image natt:local)
ok external tools  aprove, muterm, natt
```

You can end up the installation check by running some tests on the transformers---transformers' tests need only Maude, and a couple of minutes:

```
./run-tests.sh
```

## Running it

```
python3 mtt.py FILE MODULE
```

`FILE` is a Maude file (`.maude`) and `MODULE` the name of the module in it
whose equations are to be proved terminating; the file is loaded as Maude
would (a `quit` at its end does no harm). For instance, with an example
that comes with MTT:

```
python3 mtt.py examples/swap-ren.maude SWAP-REN
```

```
MTT 2.0: SWAP-REN in examples/swap-ren.maude
  module  2 equations
  route nosorts           NOSORTS
  route nosorts+innermost NOSORTS
  nosorts+innermost      aprove   YES         0.9 s
  nosorts                aprove   YES         1.0 s
answer (1.2 s): YES: the equations of SWAP-REN terminate (route nosorts, AProVE)
```

The `module` line says what MTT found in the module; each
`route` line is one sequence of transformations (by the transformers named)
that applies to it; the lines below are the answers of the tools on each
route, as they come in, with their times; the last line is the answer.
Before it, MTT prints the proof (the transformations, why each one is
sound, the rewrite system and the tool's proof); `--proof FILE` writes it
to a file instead.

The answer is one of:

| Answer | Meaning | Exit status |
|---|---|---|
| `YES` | the module terminates; the route and tool that proved it are named | 0 |
| `NO` | the module does not terminate, or, with conditions, is not operationally terminating (only when the transformations changed nothing; a tool's `NO` on a transformed module says nothing about the original) | 4 |
| `UNKNOWN` | no tool could prove it within the time limit (60 s per run, `--timeout`) | 1 |
| `UNSUPPORTED` | the module uses something out of MTT's scope (see above) | 2 |
| `ERROR` | something went wrong: the file, the module name, or a program | 3 |

Options: `--all` (the equations and rules of a system module), `--routes`,
`--tools` (e.g. `--tools aprove`), `--timeout`, `--jobs`, `--keep-going`,
`--proof FILE` (the proof, otherwise printed), `--out DIR` (the TPDB
problems and the proof), `--json`, `-v` (also the routes left out, and
why); `python3 mtt.py --help` lists them, and `docs/mtt.md` explains them.
`examples/` has one small module per feature.

## Requirements and versions checked

| For | Needs | Checked with |
|---|---|---|
| `mtt.py`, the transformers | Python 3.8 or later; Maude alpha 165 or later (module transformers) | Python 3.12.12; Maude alpha 167 (macOS arm64) |
| AProVE | Java 11 or later, `aprove.jar` (in `APROVE_JAR`); Yices 2 (optional) for its SMT problems | release `master_2026_02_15` on OpenJDK 23.0.1; Yices 2.7.0 |
| MU-TERM | its binary (Linux x86-64), or Docker (on macOS, Colima) and the image `raulgut/muterm-image:term-comp2025` | MU-TERM 5.0 in that image |
| NaTT | its binary and `z3`, or Docker (on macOS, Colima) and NaTT's image, built with `backends/natt-docker/build.sh` | NaTT 2.2, commit `eed88db`, with Z3 from Debian 12 |

Docker 29.10.1 and Colima 0.10.3 on macOS, Apple silicon.
`docs/installation.md` gives more details on each program.

## Layout

| Path | What |
|---|---|
| `mtt.py` | the program: the module's features, its routes, the tools in parallel, one form of output |
| `backends/termination.py` | its engine: the routes, the TPDB problems, the tools |
| `backends/tpdb.maude` | what the engine reads of a module (operators, equations, features) |
| `rl2eq.maude`, `id-remove.maude`, `nosorts.maude`, `mb2os.maude`, `os2u.maude`, `unravel.maude` | the transformers of the routes: rules, identities, sorts forgotten, memberships, sorts in the names, conditions |
| `backends/muterm-local.sh`, `backends/natt-local.sh`, `backends/trs2xtc.py` | MU-TERM and NaTT, installed or in containers; TPDB to XTC for NaTT |
| `backends/yices1-shim/` | the Yices 1 command line for AProVE |
| `mttenv.py`, `mtt.env.example` | where the programs are (copy to `mtt.env`, not in git) |
| `mttload.py` | loads the user's file without its `quit` |
| `examples/` | one example per feature |
| `tests/`, `run-tests.sh` | the transformers' tests |
| `docs/` | the user documentation (Sphinx): `docs/README.md` says how to build it |

## Documentation

The user documentation (installation, a first session, `mtt.py`'s options
and outputs, the routes, the transformers, the examples, the tests) is a set
of navigable HTML pages built with Sphinx from the Markdown sources in
[`docs/`](docs/)at <https://narudocap.github.io/mtt/>. 
The pages are also readable on GitHub as they are: start with
[installation](docs/installation.md), [getting started](docs/getting-started.md)
and [mtt.py](docs/mtt.md).
