# The transformers one by one

`termination.py` chains four module transformers; `RPO` and `POLY` use two of
them (`MB2OS`, `UNRAVEL`) before searching. Each one can be applied on its own,
and its result inspected, with `make N is T[M] endm` and `show all N .`. Each
preserves termination downwards: if the equations of the result terminate,
those of `M` do. All the examples below are in
{src}`examples/transformers/transformers.maude`:

    cd examples/transformers
    env -u MAUDE_LIB /Users/duran/Maude/2026-11-23/maude transformers.maude

## UNRAVEL: matching conditions

{src}`unravel.maude`. `UNRAVEL[M]` turns the conditional equations with extra
variables (bound by matching conditions) into unconditional equations over
fresh operators (Marchiori's unraveling). `UNRAVEL[M](all)` unravels every
executable conditional equation, for tools that do not take conditions
together with axioms.

```maude
fmod DIV is
  ...
  ceq half(s s N) = s Q if Q := half(N) .
endfm
make DIV-U is UNRAVEL[DIV] endm
```

```maude
fmod DIV-U is
  ...
  op U1-DIV : [Nat] [Nat] -> [Nat] .
  eq U1-DIV(Q:Nat, N:Nat) = s Q:Nat .
  eq half(s s N:Nat) = U1-DIV(half(N:Nat), N:Nat) .
endfm
```

An equality or membership condition is not tested by the unraveled equations:
they rewrite in more cases, so their termination implies that of `M`. The
result is for termination analysis, not for evaluation.

## MB2OS: memberships

{src}`mb2os.maude`. `MB2OS[M]` replaces memberships by membership predicates
(Lucas and Meseguer's order-sorted way): the sorts given by memberships become
a kind sort, and equations on them get conditions `isS(X) = mb-tt`.

```maude
fmod EVEN is
  sorts Even Nat .
  subsort Even < Nat .
  ...
  mb s s E : Even .
  eq half(s s E) = s half(E) .
endfm
make EVEN-MB is MB2OS[EVEN] endm
```

```maude
fmod EVEN-MB is
  sorts Kind-Nat MbTruth .
  ...
  ceq half(s s E:Kind-Nat) = s half(E:Kind-Nat) if isEven(E:Kind-Nat) = mb-tt .
  ceq isEven(s s E:Kind-Nat) = mb-tt if isEven(E:Kind-Nat) = mb-tt .
  ...
endfm
```

## ID-REMOVE: identities

{src}`id-remove.maude`. `ID-REMOVE[M]` removes the identity attributes
(`id:`, `left-id:`, `right-id:`), adding the identity laws as variant
equations and replacing each equation by its variants with respect to them,
so that the result computes what `M` computes.

```maude
make NLIST-ID is ID-REMOVE[NLIST] endm
```

```maude
fmod NLIST-ID is
  ...
  op _;_ : List List -> List [ctor assoc prec 41 gather (e E)] .
  eq X:[List] ; nil = X:[List] [variant] .
  eq nil ; X:[List] = X:[List] [variant] .
  eq X:[List] ; nil ; Y:[List] = X:[List] ; Y:[List] [variant] .
  eq len(N:Nat) = s len(nil) .
  eq len(nil) = 0 .
  eq len(N:Nat ; L:List) = s len(L:List) .
endfm
```

## OS2U: sorts

{src}`os2u.maude`. `OS2U[M]` moves the sorts into the names of the operators
(Ölveczky and Lysne's transformation, as adapted by Lucas and Meseguer), for
tools without sorts: one sort `U`, an operator per list of argument sorts,
each equation specialized, and guarded coercions for terms whose sort goes
down. `M` must have neither memberships (apply `MB2OS` first) nor identities
(apply `ID-REMOVE` first).

```maude
make NLIST-U is OS2U[NLIST-ID] endm
```

```maude
fmod NLIST-U is
  sort U .
  op _;_-K-List : U U -> U [assoc prec 41 gather (E &)] .
  op len-List : U -> U .
  op len-Nat : U -> U .
  ...
  eq len-List(N-Nat:U ; L-List:U -K-List) = s len-List(L-List:U) -Nat .
  eq len-List(s Y1:U -Nat) = len-Nat(s Y1:U -Nat) .
  ...
endfm
```

An operator with axioms is not specialized: it becomes one operator for its
kind (`_;_-K-List`), with its axioms.
