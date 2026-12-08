# External termination tools

For modules that `RPO`, `POLY` and `POLY+RPO` do not prove: the module is taken
by termination-preserving transformers to what a termination tool accepts,
written in the (old) TPDB format, and given to the tool. Described in
the MTT 2.0 report (repository `mtt-docs`, `latex/`), Section "From Maude modules to
termination tools".

| File | What |
|---|---|
| `termination.py` | The driver: `python3 termination.py FILE MODULE [--tools aprove,muterm,muterm-web] [--timeout S] [--keep DIR] [--innermost] [--json]` (run with `../poly/.venv/bin/python`; the tools run in parallel and the first YES or NO wins). Pipeline: `ID-REMOVE` (identities), `MB2OS` (memberships), `OS2U` (sorts), `UNRAVEL(all)` (conditions, only together with assoc or comm axioms), each only if needed; then the TPDB problem, with `(THEORY (AC f) (C g) (A h))` or conditions, and the tools. `--innermost`: see below. |
| `tpdb.maude` | What `termination.py` reads from the transformed module: its equations with the structure of their conditions (`tpdbEqs`), whether it has axioms (`tpdbAxioms`), the operators with `strat` (`tpdbStratOps`). |
| `muterm-local.sh`, `muterm-docker/` | MU-TERM in a Linux x86-64 container (Colima): `muterm-local.sh FILE [TIMEOUT]`; `MUTERM_IMAGE`, `MUTERM_BIN` choose another image or binary. `muterm-docker/build.sh` builds the image `muterm:local`. |

`--innermost`: Maude evaluates equations innermost (arguments first) unless a
`strat` attribute says otherwise, so innermost termination is enough, and it is
easier to prove. The problem gets `(STRATEGY INNERMOST)` only when that is
sound: `OS2U` is the only step and the module has no subsorts (then `OS2U`
only renames operators), and no operator in the equations has a `strat`
attribute (`innermost_ok` in `termination.py`; for `ID-REMOVE`, `MB2OS`,
`OS2U`'s coercions and `UNRAVEL` it is not shown). MU-TERM gets it, also with
conditions, but not with a `THEORY` (it drops conditions there, and innermost
modulo axioms is untested); AProVE only for plain TRSs (it refuses innermost
with conditions or axioms). The answer says which tools got it.
On the 84 gap problems AProVE does not prove, MU-TERM with `--innermost`
proves 22 (60 s, 4 jobs), instead of 7: 15 more, all unconditional
(`mtt-docs`: `experiments/backends/results-gap-muterm-innermost.json`). They prove innermost termination,
what Maude's evaluation needs, not termination of the TPDB problem.

Tools:
- **AProVE** (`/Users/duran/software/aprove-2026-02-15/aprove.jar`, release
  `master_2026_02_15`, local; the release of February 2024 is still in
  `/Users/duran/software/aprove.jar`): reads the old TPDB format (and, this
  release, ARI); accepts plain, AC/C/A, conditional (oriented),
  context-sensitive or innermost problems, but not two of these together;
  no sorts. It calls `yices -e FILE`, Yices 1's command line and language
  (SRI's Yices 1 download is refused). The driver puts
  `/Users/duran/software/yices1-shim` first on AProVE's PATH: its `yices`
  translates for Yices 2 (`nat` as `int` with `>= 0`, also at the applications
  of functions into `nat`; `(show-model)`; the model printed as Yices 1's
  `(= x v)` lines). `yices -d` (DIMACS) is not translated, and AProVE falls back
  on its own SAT solver there.
- **MU-TERM** (`--tools muterm`: `muterm-local.sh`, MU-TERM for Linux x86-64
  in a Colima container; by default the TermCOMP 2025/2026 image
  `raulgut/muterm-image:term-comp2025`, which Raúl Gutiérrez recommends (no
  significant changes since; it is what he runs on his Mac, with Docker);
  `muterm-docker/` builds `muterm:local`, the older binary; `--tools muterm-web`: its
  web interface, `http://zenon.dsic.upv.es/muterm/filter.php`, which sends the
  problem to an external server, only on request). The website calls the
  current release 6.0.4 (2019), but every binary prints "version 5.0": ours
  (April 2024), and the TermCOMP 2025/2026 one (June 2024; Docker Hub
  `raulgut/muterm-image:term-comp2025`, archived on Zenodo, record 22045719,
  copy in `/Users/duran/software/muterm-termcomp2025/muterm.tar.gz`, an OCI
  archive: `docker load -i` it, or `docker pull` the image; same answers as
  the older binary on the gap problems tried). The competition's `solver`
  script converts ARI to TPDB and calls the same `./muterm`; we give it TPDB
  directly, which also allows `(STRATEGY INNERMOST)`. StarExec, where 6.0.3 was, is gone.
  MU-TERM's OBJ/Maude reader crashes on every module, in all these builds and
  on the web (`src/Parser/OBJ/Parser.hs: Missing field in record construction
  trsEquations`: a bug of the binary), so it gets TPDB too.
  `raulgut/muterm-gtrs-image:term-comp2026` (removed too; `docker pull` it;
  `MUTERM_BIN=muterm-gtrs`, "MU-TERM
  for GTRSs, version 0.1"; input without the `CONDITIONTYPE` line) proves
  termination of the rewrite relation of a CTRS, not operational termination
  (no dependency pairs into the conditions): not enough for Maude, which
  evaluates the conditions.
  It reads conditions `->` and `-><-` (not `==`), and `STRATEGY INNERMOST`
  together with conditions (AProVE refuses that); with conditions and a
  `THEORY` it drops the conditions: it has no termination modulo axioms for
  conditional rules and proves the underlying TRS (confirmed by S. Lucas and
  R. Gutiérrez, who will add a warning or an error).

Conditions: `U := V` is written `V -> U`; `U = V` is written `U -> V` when `V`
has no defined symbol (no root of a left-hand side; then every instance by
normal forms is a normal form, so the condition is exactly reachability, as in
the oriented CTRSs of the TPDB, e.g. `C = true`), `V -> U` when `U` has none,
and `U -> Z, V -> Z` (`Z` fresh) otherwise. The join through `Z` loses proofs:
on the 15 conditional problems AProVE did not prove at first, the oriented form
gives 12 YES (AProVE 9, MU-TERM 7), the join form 5 (MU-TERM).
`-><-` is not used: MU-TERM proves less with it than with `->`.

A `YES` proves the module terminating. A `NO` only says that the transformed
system does not terminate: the transformations add rewrites (UNRAVEL does
not test equality conditions; OS2U relabels and specializes).

The benchmark runs (`probe-backend.py`) and their results are in the repository
`mtt-docs`, `experiments/backends/`.
