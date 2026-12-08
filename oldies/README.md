# Old versions

Kept for reference; nothing loads them.

- `mtt-1.5/`: MTT 1.5 (Full Maude, part of MFE), the version MTT 2.0 rebuilds:
  `mtt.maude` (the tool), `MTT-transformations.1.5h.maude` to `1.5l.maude`
  (its transformations, by release), `termcheck.maude`, `mtt-dummy.maude`.
- The other files: earlier versions of MTT 2.0's transformers, mostly `RPO`,
  as below.

## Earlier versions of the transformers

Moved from the transformers project on 2026-12-08; the rows for `eq2rl-predefined-imports.maude`, `rl2eq-six-args.maude` and `id-remove-top-variants.maude` refer to files that stayed there. Paths inside some files still point to the old location, `module-transformations/`.

| File | What it was |
|------|-------------|
| `rpo-ctor-classes.maude` | `RPO` until Nov 17th 2026: the classes of the operators (unity < ctor < defined) compared before the numbers, as NuITP does, and requirements only between operators of one class. |
| `rpo-nuitp-ctor-classes.maude` | `RPO-NUITP` of the same date (loads `rpo-ctor-classes.maude`): `RPO` repaired with NuITP's ordering (score, statuses, number swaps), and NuITP's verdict. The repair is now in `../rpo.maude`, with `RPO`'s order. |
| `rpo-flat-keys.maude` | `RPO` of Nov 23rd 2026, before the key of a flattened associative term was fixed: `N + N + M` got the key of a three-argument `_+_`, not declared, so RPO's own comparison took two sums with different numbers of arguments for different operators, with precedence 0. |
| `rpo-cycles-apart.maude` | An experiment of Nov 23rd 2026, not kept: when the requirements have cycles, the equations with an operator of a cycle at the top are solved apart first, and their order replaces their requirements; if that order contradicts some of them, no order is given without searching the whole module. On the TPDB problems it was slower than plain pairs (four timeouts at 600 s where pairs finish, two of them with an order) and its no-order warnings named many more equations; the running example was solved by the numbering alone. |
| `rpo-single-moves.maude` | `RPO` of Nov 23rd 2026: the repair tried one move at a time (tops swapped, an operator above or below every operator, two operators swapped), kept when it lowered the score, and stopped when none did; two operators that had to move together (`even` and `odd` below `s`) were never reached. |
| `rpo-classes-in-check.maude` | `RPO` of Nov 21st 2026: the classes broke ties between equal numbers in the comparison (its own and the copy of NuITP's check); the ready operators were numbered by given number first, then class, predicates and name; `owise` equations, non-constant special operators and equations whose left side is a variable were not rejected. |
| `rpo-no-os-check.maude` | `RPO` of Nov 19th 2026, before it checked that the module is order-sorted: memberships and membership conditions were not rejected (the latter were only compared as terms). |
| `rpo-own-check.maude` | `RPO` of Nov 17th 2026 (numbers first, classes only break ties): the repair judged by `RPO`'s own check, whose `assoc`/`comm` comparison is a multiset approximation; an equation the order contradicts (r > l) was only reported, and the result given anyway; advisories named operators, not equations. |
| `rpo-nuitp-verdict.maude` | `RPO-NUITP` of the same date (loads `rpo-own-check.maude`): `RPO`'s result plus NuITP's verdict, with NuITP's ordering (classes before numbers), and NuITP's `set module` conditions; NuITP played no part in the search. Retired: `RPO` now searches with NuITP's check (`../nuitp-check.maude`, numbers first). |
| `rpo-nuitp-test.maude` | The tests of `RPO-NUITP` (it loads `../rpo-nuitp.maude`, which is now `rpo-nuitp-verdict.maude`; not maintained). Its checks of the AC case, the repair and the advisories are now in `../rpo-test/rpo-test.maude`. |
| `rpo-order.maude` | `RPO-ORDER`, the previous version of the RPO transformer, which ran NuITP's checks on its result (recovered from the session history; it predates the alpha166 transformer API changes and is not maintained). |
| `rpo-check.maude` | `RPO-CHECK` (`checkRpo`, `rpoFailures`) on top of NuITP's own modules. Replaced by the copy of NuITP's check in `../rpo-nuitp.maude`. |
| `rpo-nuitp-core.maude` | NuITP (`NuITP-repo.maude`) without the command that starts its loop, for `rpo-check.maude`. Loading it also loads Maude's `socket.maude`, whose `SOCKET` module replaces any user module with that name. |
| `make-rpo-nuitp-core.sh` | Writes `rpo-nuitp-core.maude` from the NuITP sources. Paths inside are relative to `module-transformations/`. |
| `rpo-bound-parts-padded.maude` | `rpo.maude` before the experimental Maude (2026-11-23): an import with bound parameters became `RPO(Q)[P]{PL}`, and metadata was padded for the alpha166 first-character bug (`rpoPad`). Rebuilt from the edits of that day. |
| `eq2rl-predefined-imports.maude` | `EQ2RL` of Nov 23rd 2026, before it handled bound parameters: every import transformed with the predefined `T(OPT)[_]`, header kept, no view transformer; `EQ2RL[BIN]` was rejected by Maude. |
| `rl2eq-six-args.maude` | `RL2EQ` of Nov 23rd 2026, before it was rewritten for the manual: transformer `rl2eq` with the six arguments (EQRL called it with them), attributes function `genAttrs` (now `noNarrowing`). |
| `id-remove-top-variants.maude` | `ID-REMOVE` of Nov 23rd 2026, before the variants were computed in the flattened module: the variants of a statement were computed only with respect to the identities of the operators of its own module, so `eq f((N:Nat, S:Set{Nat})) = N` in a module importing `SET{Nat}` got no variant `f(N) = N`, and `f(3)` was not reduced in the result. It also transformed `BOOL`. |
| `smt-rpo-frozen-2026-11-25.maude`, `rpo-for-smt-rpo-frozen-2026-11-25.maude` | `SMT-RPO` frozen on Nov 25th 2026, with the `rpo.maude` it loaded, as the reference for its alternative implementations (`SE-RPO`, `FC-RPO`). Its TPDB results at 600 s are in `../../examples/tpdb/compare/`. Load it by absolute path or from this folder. |

On Nov 24th 2026 `AX-COHERENCE-COMPLETION` was renamed `AX-COH-COMPLETE` (file `ax-coh-complete.maude`, transformer operator `ax-coh-complete`, folders `ax-coh-complete-test/` and `examples/ax-coh-complete/`); the snapshots here keep the old names.

## Nov 26th 2026: FC-RPO becomes RPO

| File | What it was |
|------|-------------|
| `rpo-heuristic-2026-11-26.maude` | `RPO` until Nov 26th 2026, the heuristic transformer: requirements (`f >> g` for every operator of the right side and conditions), a bottom-up numbering in a topological order of them, greedy lex statuses, and a local-search repair (single moves, then pairs) judged by NuITP's check. Also the core that `SMT-RPO` and `FC-RPO` loaded. |
| `smt-rpo-2026-11-26.maude` | `SMT-RPO` of the same date (loads `rpo-heuristic-2026-11-26.maude`): the SMT encoding, with the order read off by a linear scan of the candidates (`leastC`, `readStats`/`fixStats`, `readOrder`/`lowest`). |
| `fc-rpo-2026-11-26.maude` | `FC-RPO` of the same date (loads `smt-rpo-2026-11-26.maude`): `SMT-RPO` with fewer questions (galloping search, the min-variable query), with the switches of its experiments (`fcGallop`, `fcMinVar`, `fcRange`, `fcStatBisect`). It is now `RPO`, in `../rpo.maude`, with the switches fixed at their defaults and its own names (`fcSearch` is `rpoSearch`). Its tests were `../rpo-test/fc-rpo-test.maude` (FC-RPO against SMT-RPO), kept as `fc-rpo-test-2026-11-26.maude`. |

## Dec 2nd 2026: equivalent operators

| File | What it was |
|------|-------------|
| `rpo-before-ties-2026-12-02.maude` | `rpo.maude` before equivalent operators: every operator a different number (`distinct` in the encoding), rule 4 only for the same operator, in `rpoGt` and in the copy of NuITP's check. Load it from `..` (its `sload unravel.maude` and `mb2os.maude` are relative). |
