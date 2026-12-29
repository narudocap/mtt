# MTT's engine and the external tools

| File | What |
|---|---|
| `termination.py` | The engine of `mtt.py` (a library): the module's features, the routes (`routes`), building each one with the transformers (`build`), the TPDB problem (`tpdb`), the tools (`tools_for`, `tool_command`), and the parallel runs (`Run`, `termination`). Its docstring describes the routes; `docs/routes.md` too. |
| `tpdb.maude` | What the engine reads of a module, at the meta level (`TPDB-OUT`): its operators with their attributes (`tpdbOps`), its equations and rules with their conditions (`tpdbEqs`, `tpdbRules`), its features (`tpdbInfo`). |
| `yices1-shim/yices` | Yices 1's command line for AProVE, run by Yices 2 (`YICES2`): see below. |
| `muterm-local.sh`, `muterm-docker/` | MU-TERM, `muterm-local.sh FILE [TIMEOUT]`: the binary `MUTERM` if set (in the copy of the image's folder `/app`, with the programs it calls), otherwise in a Linux x86-64 container (Colima); `MUTERM_IMAGE`, `MUTERM_BIN` choose another image or binary. `muterm-docker/build.sh` builds the image `muterm:local`. |
| `natt-local.sh`, `natt-docker/`, `trs2xtc.py` | NaTT, `natt-local.sh FILE [TIMEOUT]`: the binary `NATT` if set (with `z3` on the `PATH`), otherwise in the image `NATT_IMAGE` (`natt-docker/build.sh`); the problem converted to XTC by `trs2xtc.py`. |

What the tools take:

- **AProVE** (`APROVE_JAR`, run with `JAVA`; checked with release
  `master_2026_02_15`): reads the old TPDB format (and ARI); accepts plain,
  AC/C/A, conditional (oriented), context-sensitive or innermost problems,
  but not two of these together (innermost and context-sensitive together,
  innermost context-sensitive rewriting, it takes); no sorts. It calls `yices -e FILE`, Yices
  1's command line and language (Yices 1 can no longer be downloaded). The
  engine puts `yices1-shim/` first on AProVE's PATH: its `yices` (which runs
  `YICES2`) translates for Yices 2 (`nat` as `int` with `>= 0`, also at the
  applications of functions into `nat`; `(show-model)`; the model printed as
  Yices 1's `(= x v)` lines). `yices -d` (DIMACS) is not translated, and
  AProVE falls back on its own SAT solver there.
- **MU-TERM** (`--tools muterm`: `muterm-local.sh`; by default the TermCOMP
  2025/2026 image `raulgut/muterm-image:term-comp2025`, which its authors
  recommend). Every binary prints "version 5.0".
  MU-TERM's OBJ/Maude reader crashes on every module (`src/Parser/OBJ/Parser.hs:
  Missing field in record construction trsEquations`), so it gets TPDB too.
  It reads conditions, a strategy (innermost, context-sensitive) and a
  `THEORY`, but with a `THEORY` it drops the conditions and the
  context-sensitivity (it proves the underlying TRS: confirmed by S. Lucas
  and R. Gutiérrez for conditions; for the replacement map, it answered `NO`
  on a problem that terminates with it), so the engine does not give it
  those combinations.

A `YES` proves the module terminating (under Maude's strategy, on the
`+innermost`, `+innermost+cs` and `+cs` routes). A `NO` only says that the transformed
system does not terminate: the transformations add rewrites.

The benchmark runs and their results are in the repository `mtt-docs`,
`experiments/mtt/`.
