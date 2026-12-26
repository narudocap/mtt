# Running MTT: mtt.py

    python3 mtt.py FILE MODULE [options]

`FILE` is loaded as Maude loads it, with the files it loads; a `quit` in it
(or in a file it loads) is not obeyed: the file is read up to it, which is
what Maude reads of it ({src}`mttload.py`).

What is checked: the equations of the module (as MTT 1.5's `check
termination functional part`); with `--all`, for a system module, its
equations and its rules together, as MTT 1.5's `check termination` did:
every rule becomes an equation (`RL2EQ`), and the whole is proved
terminating ([What is checked](routes.md#what-is-checked) says why that is
enough and not necessary).

The equations of the modules it imports count too (the module is
flattened), and so do the equations of `BOOL` when it is included, as it is
by default.

## Options

`--all`
: for a system module, check its equations and rules together (default:
  its equations).

`--routes R1,R2,...`
: the routes to try, as MTT 1.5's paths of transformations (default: every
  feasible one; see [The routes](routes.md)): `nosorts`, `nosorts+unravel`,
  `os2u`, `os2u+unravel`, `nosorts+innermost`, `nosorts+innermost+cs`,
  `nosorts+cs`, `nosorts+unravel+cs`. A route that does not apply to the
  module is left out all the same. To prove termination of rewriting, not
  of Maude's strategy, name the routes without `+innermost` and `+cs`.

`--tools aprove,muterm`
: the tools to run, comma-separated, of `aprove`, `muterm` and `natt`
  (default: those available).

`--timeout S`
: seconds per run of a tool (default 60); the transformations of a route get
  that and 60 more.

`--jobs N`
: runs of the tools at a time (default 6); the others wait.

`--keep-going`
: do not stop at the first `YES`: every route and tool runs to its end (to
  compare them).

`--proof FILE`
: write the proof to `FILE` instead of printing it ([The proof](#the-proof)).

`--out DIR`
: keep, in `DIR`, the TPDB problem of each route (`MODULE.ROUTE.trs`) and
  the proof (`MODULE.proof.txt`).

`--json`
: the result as one JSON object.

`-v`, `--verbose`
: the routes left out and why, the runs stopped, the warnings of loading
  the file.

`--check`
: what is installed, with versions, and which tools can run.

## What it gives

First the module's features and its routes, with the transformers of each;
then a line for each answer of a tool, as it comes; with a `YES`, the proof
([below](#the-proof)); then the answer. The outputs in these pages leave
the proof out.

```
MTT 2.0: NAT-AC in examples/nat-ac.maude
  module  27 equations (3 conditional), subsorts, identities, assoc/comm axioms
  route nosorts+unravel   ID-REMOVE NOSORTS UNRAVEL(all)
  route os2u+unravel      ID-REMOVE OS2U UNRAVEL(all)
  not nosorts             conditions and assoc/comm axioms together: no tool takes both
  not nosorts+cs          no strategy leaves an argument unevaluated
  not nosorts+innermost   not sound with subsorts or memberships, identities, conditions, assoc/comm axioms
  not nosorts+innermost+cs every operator evaluates all its arguments: +innermost
  not os2u                conditions and assoc/comm axioms together: no tool takes both
  nosorts+unravel        aprove   YES         1.8 s
  os2u+unravel           muterm   STOPPED     1.8 s
  nosorts+unravel        muterm   STOPPED     1.8 s
  os2u+unravel           aprove   STOPPED     1.8 s
answer (1.9 s): YES: the equations of NAT-AC terminate (route nosorts+unravel, AProVE)
```

Each tool's answer is one of `YES`, `NO`, `MAYBE`, `TIMEOUT`, `ERROR` and
`STOPPED` (stopped because a route was proved, or because the other tool
answered `NO` on the same problem).

The answer is `YES` (with the route and the tool), `NO` (likewise),
`UNKNOWN`, `UNSUPPORTED` or `ERROR` (for instance, no such module in the
file); the exit status is 0, 4, 1, 2 or 3. A `NO` comes only from the route
`nosorts`, when that route changes nothing and its problem rewrites exactly
as the module does ({ref}`When a NO is the module's <no-answer>`); for a
conditional module it is operational non-termination (the answer and the
proof, *Operational non-termination proof by MTT 2.0*, say so), which does
not exclude that every rewrite sequence is finite. Any
other `NO` is about the transformed system, and says nothing about the
module: the answer is then `UNKNOWN`. A `YES` on a `+innermost`, `+innermost+cs` or `+cs` route proves
that Maude's evaluation terminates (with its strategy), not that every
rewriting does: the answer says so. When a route for full rewriting
answers `YES` up to three seconds after one of those, its answer is
preferred.

An `advisory:` line, before the answer, says when `BOOL`, included by
default, is all that stands in the way: its sort and its special operators
`_==_` and `_=/=_` keep a `NO` from being the module's, or its assoc/comm
axioms, with the conditions, rule `nosorts` out. If the module does not use
`BOOL`, `set include BOOL off .` before it removes them (and
`protecting TRUTH-VALUE .` gives back the sort `Bool` with `true` and
`false`, which is enough for the conditions, though not for a `NO`, which
needs one sort).

With `--json`, the object has `answer`, `by` (`route` and `tool`), `checked`
(`equations`, or `equations and rules`), `features`, `routes` (one per
route: its `steps`, the summary of its problem, `rules`, `conditional`,
`theory`, `strategy`, and the `answers` of the tools, with their times),
`excluded` (the routes left out, and why), `proof` (the text below) and
`seconds`.

## The proof

With a `YES` comes a proof, printed before the answer, or written to the
file `--proof` names. It is plain text, in five parts:

1. the route, step by step, with why each step preserves termination
   downwards (if its result terminates, what it takes does), the writing of
   the TPDB problem, and, on a strategy route, why the strategy covers
   Maude's evaluation;
2. the names of the problem: each TPDB name with the operator of the last
   module it stands for (`cons` for `_:_`, `n0` for `0`, ...);
3. the problem given to the tool;
4. the tool's proof, as it gives it (AProVE's in its plain-text format,
   MU-TERM's in its own), which says which techniques it used and, for each,
   the orderings or interpretations found;
5. the conclusion.

For `LAZY` (abridged):

```
Termination proof by MTT 2.0

Claim: the equations of LAZY (.../examples/lazy.maude)
terminate under Maude's strategies (innermost context-sensitive).
Route nosorts+innermost+cs, proved by AProVE.

1. From the module to a rewrite system. Each step preserves termination
downwards: if its result terminates, so does what it takes.

  1.1 NOSORTS
      The sorts are forgotten: one sort, every variable matches every term,
      ...
  1.2 The TPDB problem
      ...
  1.3 The strategy
      Each strategy is a list of arguments followed by the top (as
      if_then_else_fi's, strat (1 0)), so each of Maude's steps is an
      innermost step of context-sensitive rewriting with the arguments of the
      strategies as replacement map.

2. The names of the problem (TPDB name: operator of the last module, arity).

  cons             _:_/2
  from             from/1
  ...

3. The problem given to AProVE.

  (VAR N S)
  (STRATEGY INNERMOST)
  (STRATEGY CONTEXTSENSITIVE
    (cons 1)
    (from 1)
    ...
  )
  (RULES
    from(N) -> cons(N,from(s(N)))
    hd(cons(N,S)) -> N
    tl(cons(N,S)) -> S
  )

4. The proof of AProVE that the problem terminates.

  YES
  ...
  Innermost Termination of the given CSR could be proven:

  (0) CSR
  (1) CSDependencyPairsProof [EQUIVALENT, 0 ms]
  ...

5. Conclusion: the problem terminates (innermost, context-sensitive), so, by
1, the equations of LAZY terminate under Maude's strategies (innermost
context-sensitive).
```

The replacement map lists every operator of the problem: an operator
without a `strat` attribute has all its arguments, as Maude's default
strategy evaluates them all.

## Examples

    python3 mtt.py examples/coins.maude COINS --all        # equations and rules
    python3 mtt.py examples/coins.maude COINS-LOOP         # its equations; its rules loop
    python3 mtt.py examples/lazy.maude LAZY                # a strategy: nosorts+innermost+cs
    python3 mtt.py examples/nat-id-loop.maude NAT-ID-LOOP  # does not terminate

{src}`examples/coins.maude`:

```
MTT 2.0: COINS in examples/coins.maude
  module  4 equations, 2 rules, subsorts, identities, assoc/comm axioms
  route nosorts           ID-REMOVE NOSORTS RL2EQ
  route os2u              ID-REMOVE RL2EQ OS2U
  os2u                   aprove   YES         2.8 s
answer (3.1 s): YES: the equations and rules of COINS terminate (route os2u, AProVE)
```

{src}`examples/lazy.maude`, where `_:_` does not evaluate its second
argument (`strat (1 0)`), so that the infinite stream `from(N)` is only
unfolded on demand:

```
MTT 2.0: LAZY in examples/lazy.maude
  module  3 equations, lazy strategies (_:_)
  route nosorts           NOSORTS
  route nosorts+innermost+cs NOSORTS
  route nosorts+cs        NOSORTS
  nosorts+innermost+cs   aprove   YES         1.1 s
  nosorts+cs             aprove   YES         1.4 s
  nosorts+innermost+cs   muterm   YES         1.5 s
  nosorts+cs             muterm   YES         1.6 s
  nosorts                aprove   NO          1.8 s
answer (1.9 s): YES: the equations of LAZY terminate, under Maude's strategies (innermost context-sensitive) (route nosorts+innermost+cs, AProVE)
```

Rewriting everywhere does not terminate (`NO` on `nosorts`); Maude's
evaluation, which does not rewrite inside the second argument of `_:_`,
does. Each strategy is a list of arguments followed by the top, so Maude's
steps are innermost context-sensitive ones (`+innermost+cs`); `+cs` proves
it too.
