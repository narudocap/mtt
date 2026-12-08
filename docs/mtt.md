# Running MTT: mtt.py

{src}`mtt.py` is MTT's entry point. Given a file and the name of a module in
it, it checks that the module is in MTT's scope, then tries one method after
the other, from the one whose proof is of most use to the one of least, and
stops at the first that proves that the equations terminate:

    python3 mtt.py FILE MODULE

`FILE` is loaded as Maude loads it, with the files it loads. A `quit` in it
(or in a file it loads) would end the Maude sessions of the steps, so the
steps load the file up to that `quit`, which is what Maude reads of it
({src}`mttload.py`); the same holds for `poly.py`, `se-rpo.py` and
`termination.py`.

The file is loaded as Maude loads it (its `load` commands too); a `quit` at
its end is ignored.

## The chain

```
                     MODULE
                       |
   (0) analysis: owise equations, built-in operators
       with arguments, variable left sides? --yes--> UNSUPPORTED
                       | no
       features: memberships, identities, conditions, assoc/comm axioms
                       |
   (1) rpo       RPO[M]                        --proved--> YES (an RPO, for NuITP)
                 (MB2OS, UNRAVEL, ID-REMOVE inside, when needed)
                       | not proved
   (2) poly      poly.py                       --proved--> YES (an interpretation, for MTA)
                 (MB2OS, ID-REMOVE inside, when needed)
                       | not proved
   (3) poly-rpo  poly.py --mode poly-rpo       --proved--> YES (interpretations, then an RPO)
                 (MB2OS, ID-REMOVE inside, when needed)
                       | not proved
   (4) external  termination.py: ID-REMOVE?, MB2OS?, OS2U,
                 then UNRAVEL(all) with conditions and axioms together,
                 or conditions as an oriented CTRS;
                 AProVE || MU-TERM, first YES or NO --YES--> YES (the tool's proof)
                       | NO, MAYBE, TIMEOUT
                    UNKNOWN
```

Each step is the tool of its page ([RPO](rpo.md), [POLY](poly.md),
[external tools](external.md)); `mtt.py` decides from the module's features
which transformations each one gets, runs each in its own process with a time
limit, and gives their results in one form.

A step is **skipped** when what it needs is not installed (`POLY` without a
Python with `maude-se`; `external` without AProVE and MU-TERM: see
`python3 mtt.py --check`), and **not applicable** when its tool does not take
the module.

## Options

`--methods rpo,poly,poly-rpo,external`
: the steps to try (default: all of them), always in the order of the chain.

`--timeout S`
: seconds per step (default 60). For `external`, the time each tool gets;
  the transformations before it get as much again.

`--tools aprove,muterm`
: the external tools, run in parallel (default: those available).
  `muterm-web` sends the problem to MU-TERM's web server, and is only used
  when named.

`--innermost`
: the external tools prove innermost termination, Maude's strategy, where
  that is sound (see [external tools](external.md#innermost)).

`--all`
: run every step, also after one has proved the module (to compare them).

`--out DIR`
: keep the proofs in `DIR`: `MODULE.rpo.maude` (the module with its RPO),
  `MODULE.poly.json`, `MODULE.poly-rpo.json` (the interpretations, and what
  each proves), `MODULE.external.txt` (the tool's proof) and the TPDB problems
  given to the tools (`MODULE.TOOL.trs`).

`--json`
: the result as one JSON object.

`-v`, `--verbose`
: the messages of each step (the equations not proved, the transformations
  applied) and the route of the external step.

`--check`
: what is installed, with versions, and which external tools can run.

## What it gives

For {src}`examples/external/swap-ren.maude`, with every step:

    python3 mtt.py examples/external/swap-ren.maude SWAP-REN --all -v

```
MTT 2.0: SWAP-REN in examples/external/swap-ren.maude
  scope     ok             2 equations, no memberships, no identities, no assoc/comm (0.1 s)
  rpo       not-proved     no order: every order contradicts some equation (0.1 s)
      Warning: RPO: no order given: the best order found contradicts this equation (r >= l, or a
          condition side >= l), which no extension of it can orient:
          [ren] r(n(X:S)) = n(r(sw(X:S)))
  poly      partial        1 of 2 equations proved (0.2 s)
      input: SWAP-REN
  poly-rpo  proved         2 equations removed by interpretations (2 rounds), RPO proves the other 0 (0.2 s)
      input: SWAP-REN
  external  proved         YES by aprove (steps OS2U; 2 rules) (0.8 s)
      route: OS2U
answer: YES: the equations of SWAP-REN terminate (proved by poly-rpo)
```

{src}`examples/nat-id-loop.maude` is a module whose equations do not
terminate (`s M + N = s (M + N)` with `0` the identity of `_+_` rewrites `s 0`
to itself): every step fails, `rpo` with a warning naming the variant
`s M = s M`, and the answer is `UNKNOWN`. No step proves non-termination.

Each step ends with one status:

| Status | Meaning |
|---|---|
| `proved` | the step proves that the equations terminate |
| `partial` | an order or interpretation that proves some equations, not all |
| `not-proved` | no proof (for `external`, the tools' answers: a `NO` says nothing about the module, since the transformations add rewrites) |
| `not-applicable` | the step's tool does not take the module |
| `skipped` | what the step needs is not installed |
| `timeout`, `error` | no answer in time; the step failed |

The answer is `YES` (proved, by the step named), `UNKNOWN`, `UNSUPPORTED`
(out of scope: `owise` equations, built-in operators with arguments) or
`ERROR` (for instance, no such module in the file); the exit status is 0, 1,
2 or 3.

With `--json`, the object has `answer`, `by` (the step that proved it),
`features` (`equations`, `conditional`, `memberships`, `identities`,
`axioms`), and `stages`, one per step run, each with `stage`, `status`,
`summary`, `seconds` and `details` (the step's own result: the module with
its RPO, the interpretations, the external tools' answers and proof).
