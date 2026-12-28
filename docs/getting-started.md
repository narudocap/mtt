# Getting started

## A first example

{src}`examples/swap-ren.maude` is an unsorted, unconditional module:

```maude
set include BOOL off .

fmod SWAP-REN is
  sort S .
  ops n r sw : S -> S .
  var X : S .
  eq [ren] : r(n(X)) = n(r(sw(X))) .
  eq [push] : sw(n(X)) = n(sw(X)) .
endfm
```

    python3 mtt.py examples/swap-ren.maude SWAP-REN

```
MTT 2.0: SWAP-REN in examples/swap-ren.maude
  module  2 equations
  route nosorts           NOSORTS
  route nosorts+innermost NOSORTS
  nosorts+innermost      aprove   YES         0.9 s
  nosorts                aprove   YES         1.0 s
answer (1.2 s): YES: the equations of SWAP-REN terminate (route nosorts, AProVE)
```

The module is a rewrite system as it is, once `NOSORTS` has forgotten its
one sort (route `nosorts`); a second route asks for innermost termination,
which is Maude's strategy for equations. AProVE proves both, with the
dependency pair framework (no recursive path ordering proves `ren`, which
needs `r` above `n` and `n` above `r`); the answer is the proof of
termination of rewriting, preferred to the innermost one when it comes up
to three seconds later.

## A module with sorts, memberships and conditions

{src}`examples/even-odd-mb.maude` has a subsort, a membership and a
conditional equation:

```maude
fmod EVEN-NAT is
  sorts Even Nat Bool .
  subsort Even < Nat .
  ...
  mb s s E : Even .
  ...
  ceq half(s s N) = s half(N) if even(N) = True .
endfm
```

    python3 mtt.py examples/even-odd-mb.maude EVEN-NAT -v

```
MTT 2.0: EVEN-NAT in examples/even-odd-mb.maude
  module  5 equations (1 conditional), 1 membership, subsorts
  route nosorts           NOSORTS
  route nosorts+unravel   NOSORTS UNRAVEL(all)
  route os2u              MB2OS OS2U
  route os2u+unravel      MB2OS OS2U UNRAVEL(all)
  not nosorts+cs          no strategy leaves an argument unevaluated
  not nosorts+innermost   not sound with subsorts or memberships, conditions
  not nosorts+innermost+cs every operator evaluates all its arguments: +innermost
  nosorts                aprove   YES         1.5 s
  os2u+unravel           muterm   STOPPED     1.4 s
  nosorts                muterm   STOPPED     1.5 s
  os2u                   muterm   STOPPED     1.4 s
  nosorts+unravel        muterm   STOPPED     1.4 s
  os2u+unravel           aprove   STOPPED     1.4 s
  nosorts+unravel        aprove   STOPPED     1.4 s
  os2u                   aprove   YES         0.7 s
answer (2.3 s): YES: the equations of EVEN-NAT terminate (route nosorts, AProVE)
```

Four routes: the sorts forgotten (`nosorts`: `NOSORTS` drops the membership) or
put into the names of the operators (`os2u`: `MB2OS` turns the membership
into a predicate, `OS2U` the sorts into names), and the condition given to
the tools as a condition, or unraveled (`+unravel`). Each route gives a TPDB
problem, which the installed tools (AProVE, MU-TERM, NaTT) get at the same time; the first `YES`
stops the other runs (`STOPPED`; one may answer before it is stopped). With
`-v`, the routes left out are listed with the reason, and so are the runs
stopped. [The routes](routes.md) explains them.

## The answer

`YES`
: the equations (and rules) terminate. The proof comes with it: the
  route, why each step is sound, the problem and the tool's proof
  ([The proof](mtt.md#the-proof)); `--proof FILE` writes it to a file.

`NO`
: the equations (and rules) do not terminate; with conditional ones, they
  are not *operationally* terminating: the evaluation of a condition may
  not end, even if there is no infinite rewrite sequence. Only from the
  route `nosorts`, when the module is already a rewrite system: one sort,
  no memberships, no identities, no `owise`, ...
  ({ref}`When a NO is the module's <no-answer>`). The proof says why, and
  gives the tool's.

`UNKNOWN`
: neither termination nor non-termination could be proved. A `NO` from a
  tool on any other route is about the transformed system, which rewrites
  in more cases than the module: it says nothing about the module.
  {src}`examples/nat-id-loop.maude` is a module that does loop.

`UNSUPPORTED`
: the module has, declared or imported (used or not), built-in operators
  with arguments other than `BOOL`'s polymorphic ones (those of `NAT`,
  `INT`, `STRING`, …), which C++ code evaluates, operators with the `iter`
  attribute, or a statement whose left side is a variable.

## By hand

Each transformer of the routes can be applied by itself, with
`make N is T[M] endm` ([The transformers](transformers.md)); `--out DIR`
keeps the TPDB problem of each route, which AProVE or MU-TERM can be run on
directly.
