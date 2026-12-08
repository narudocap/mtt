# SE-RPO: RPO with Maude-SE

SE-RPO is the `RPO` transformer's search (`../rpo.maude`) with the SMT problem
solved by [Maude-SE](https://github.com/maude-se) (Geunyeol Yu and Kyungmin
Bae), whose `smtCheck(F, Logic, true)` returns a model; Maude's `metaCheck`
answers only sat or unsat. It uses the same encoding (`RPO`'s `smtProblem`),
the same goal and the same refinement (`learned`, `smtRounds` = 10), but
every call gives a model. It is documented in the MTT 2.0 report (repository `mtt-docs`).
The order is read in one of two ways (`--order`):

- `pref` (the default): as `RPO`'s `readStats` and `readOrder`, so the
  decisions, and the module, are `RPO`'s. Under the goal `G` (with the
  bounds on the contradicted and proved equations), each operator's lex status is the first alternative,
  in `firstSat`'s order, that can be true. Then the precedence is built
  bottom-up: at each step, the first remaining operator in RPO's preference
  order (`rpoPrefOrder`: class, predicates, given number, name) that can be
  below all the remaining ones. Each decision is added to `G`. The model
  saves calls: a candidate already true (below all the remaining operators)
  in the current model needs no call; only the others are tested (unsat:
  ruled out; sat: its model becomes the current one); the last candidate
  is taken without a test, as `RPO` does. The saving is small: most
  tested candidates are unsatisfiable, which no model can tell (PEANO-NAT-nokinds:
  732 unsat, 81 sat, 5 witnessed by the model), so `--order pref` makes
  more calls than `RPO`, which asks about several candidates at once
  (galloping; TPDB, 210 problems: 11456 against 8976); each decision is converted once (`named`, `Xk === ...`).
- `model` (the first version, kept so that its results stay reproducible:
  `se-rpo-600.json`, `se-rpo-yices-600.json`): the order of the model of
  the last call. Each lex status is the alternative whose `L_j` is true; the
  precedence sorts the operators by their `P` values, equal values sharing a
  number (equivalent operators; only when the goal with ties is taken, see
  below, and then as many as the model has, not only those needed). This puts constructors anywhere, and
  NuITP's own `check rpo`, whose precedence puts constructors below defined
  operators whatever the numbers, rejects most of these orders on the
  Nipkow specs (`../../examples/tpdb/compare/nuitp-check/`).

The goal is `RPO`'s: every equation proved if possible; otherwise the least
number of contradicted equations, then the most proved. Maude-SE has no
optimization (its z3 connector uses `z3.Solver`, not `z3.Optimize`), so both
are found by binary search, each satisfiable call a model whose counts of
true `C_i` (`E_i`) tighten the bound. As in `RPO`, the goal is first reached
with every `P` different (`seDistinct`, a total precedence); if that leaves
some equation unproved, it is reached again with equivalent free operators
allowed (the same `P`), and taken only if it proves more equations without
contradicting more. With `--order pref` the precedence is then read as
`RPO`'s `readTies` reads it (`read_ties`: an operator shares the level of
the one below it only if it cannot be above it), so the attributes are
`RPO`'s; `seTieable` gives the free operators.

## Architecture

Maude-SE 0.0.4 (PyPI, Sep 2026) embeds its own Maude (3.5.1+se), with no
module transformers, and `rpo.maude` needs the experimental Maude
(`MODULE-TRANSFORMER`, the `rpo` attribute). So SE-RPO is split:

- `se-rpo.maude`, loaded in the experimental Maude: `seProblem` (`RPO`'s
  problem of the module), `seFormula`, `seOrder` (the order of a model, as an
  `SeModel`: `p(i, v)` for `P_i = v`, `l(j)` for `L_j` true; with
  `--order pref`, the driver's decisions written as such a model),
  `seGroups` and `sePref` (the lex alternatives per operator and the
  preference order, for `--order pref`), `seLearn` (the
  score of that order by RPO's NuITP check, and the constraints `RPO`'s
  refinement learns from it), `seStructured` and `seMsgs`;
- `se-rpo.py`, the driver: one experimental Maude session (through pipes) and
  Maude-SE through its Python bindings, in the same process. The formula,
  printed as a metaterm by the experimental Maude, is parsed in Maude-SE's
  `META-LEVEL` and brought down to `SMT-CHECK` (`downTerm`); the queries are
  `smtCheck(F and ..., 'QF_LIA, true)`;
- `se_converter.py` (z3, the default) and `se_yices.py` (Yices2, `--solver
  yices`): Maude-SE's converter and connector for that solver, adapted in the
  same way, so that the two runs differ only in the solver: the
  operators of the formulas are translated directly, the definitions
  (`G_k === ...`, and the whole formula, given as `Base === F`) are converted
  once per problem instead of on every call, and the model keeps only the
  `P`, `L`, `E`, `C` variables (Maude-SE converts every assignment back to
  Maude). Without this, the conversion took 95% of the time (QUICKSORT:
  11 s, against 3 s with it).

`se-rpo.py` is therefore not a module transformer (a transformer is a
function in the experimental Maude, and cannot call Maude-SE's Python
package). The result is the flattened module with the `rpo` and `lex`
attributes (`seOrder` of the best model) and the structured one
(`seStructured`: `M` with its own declarations annotated and its imports
transformed by `RPO('%rpo Q)`, as `RPO[M]` gives it); `--out` writes a
Maude file that rebuilds both without the solver.

## The SE-RPO transformer

`se-rpo-transformer.maude` is the same search written in Maude, as a module
transformer: `SE-RPO[M]` (module `SE-RPO`), with the order read off the
model (as `--order model`). It calls Maude-SE's `metaSmtCheck`, so it needs a
Maude with both module transformers and Maude-SE's C++ extension: the
experimental Maude with Maude-SE merged in, built as described in
`maude-se/README` and installed in
`/Users/duran/Maude/Maude-experimental-se-macos-arm64/maude`:

```sh
env -u MAUDE_LIB /Users/duran/Maude/Maude-experimental-se-macos-arm64/maude se-rpo-transformer.maude
Maude> make M-SE is SE-RPO[M] endm
```

`RPO` also runs on that binary, with the same results as on the stock one.

## Setup

```sh
cd module-transformations/se-rpo
python3 -m venv .venv                       # Python 3.12 (MacPorts), macOS arm64
.venv/bin/pip install 'maude-se[z3]'        # maude-se 0.0.4, z3-solver 4.13.0.0, pyyaml
.venv/bin/pip install 'maude-se[yices]'     # yices 1.1.6 (bindings), yices-solver 2.6.5.post24
```

(`maude-se-installer install native z3`, the C++ plugin, fails to build on
this Mac, in Maude's build script; the Python connector is used.)
Both Maudes need `MAUDE_LIB` unset; the scripts unset it themselves.

## Usage

```sh
.venv/bin/python se-rpo.py FILE MODULE [--solver z3|yices] [--order pref|model] [--rounds N] [--out RESULT.maude] [--json]
.venv/bin/python se-rpo.py ../rpo-test/specs/quicksort.maude QUICKSORT
```

It prints the equations, those the order does not prove and those it
contradicts (RPO's NuITP check), the solves (one, plus one per refinement
round) and the solver calls, the times, the advisories (or warnings) RPO
gives with that order, and the attributes.

## Tests

```sh
.venv/bin/python se-rpo-test.py [--solver yices] [--order model]   # writes se-rpo-test.maude
env -u MAUDE_LIB /Users/duran/Maude/2026-11-23/maude se-rpo-test.maude
```

On the Nipkow specs (`../rpo-test/specs/`), the running example in its first
form (`SE-NAT-AC`, in `se-rpo-test-modules.maude`), TPDB AC12 (`SE-AC12`) and
nine TPDB problems: with `--order pref`, SE-RPO's attributes (`rpo` and
`lex`) must be identical to `RPO`'s (`rpoSearch`); with `--order model`, the
score (contradicted, not proved) of SE-RPO's order must be at most `RPO`'s. `se-rpo-test.maude`
replays the orders found, without the solver: every reduction gives true.

The TPDB benchmark is `../../examples/tpdb/compare/probe-se-rpo.py
[--solver z3|yices] [--order pref|model]`: `se-rpo-pref-600.json`,
`se-rpo-yices-pref-600.json` (the default reading), and, with `--order
model`, `se-rpo-600.json`, `se-rpo-yices-600.json`.
`RPO`'s `metaCheck` uses the Yices2 linked in the experimental Maude, so the
Yices run separates the effect of fewer calls from that of the solver.
`solver-compare/` explains why Z3 is so much slower than Yices2 here (the
counting bounds on the contradicted and proved equations).
