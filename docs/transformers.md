# The transformers one by one

The routes ([The routes](routes.md)) chain six module transformers. Each can
be applied on its own, and its result inspected, with `make N is T[M] endm`
and `show all N .`. Each preserves termination downwards: if the result
terminates, `M` does. All the examples below are in
{src}`examples/transformers.maude`:

    cd examples
    env -u MAUDE_LIB $MAUDE transformers.maude

The same transformers, with others (`RPO`, `POLY`, which search for orders
themselves), are in the collection of module transformers, where they are
documented for the Maude manual; MTT keeps the copies it uses.

## RL2EQ: rules

{src}`rl2eq.maude`. `RL2EQ[M]` makes every rule an equation, with its label,
and a rewrite condition `u => v` a matching condition `v := u`. When the
equations of the result terminate, so do the equations and rules of `M`
together: rewriting with them is rewriting with the equations of the
result.

```maude
mod TOKEN is
  ...
  rl [pass] : < s N, M > => < N, s M > .
  crl [twice] : < s s N, M > => < N, s s M > if < s N, M > => < N, s M > .
endm
make TOKEN-EQ is RL2EQ[TOKEN] endm
```

```maude
fmod TOKEN-EQ is
  ...
  eq [pass] : < s N:Nat, M:Nat > = < N:Nat, s M:Nat > .
  ceq [twice] : < s s N:Nat, M:Nat > = < N:Nat, s s M:Nat >
    if < N:Nat, s M:Nat > := < s N:Nat, M:Nat > .
endfm
```

The operators keep their attributes, `strat` and `frozen` included. For
termination, MTT ignores the `frozen` attributes and builds no strategy
route when the rules are checked ({ref}`frozen`), so the
result is only taken for full rewriting.

## NOSORTS: sorts forgotten

{src}`nosorts.maude`. `NOSORTS[M]` forgets the sorts: one sort `U`, the
declarations of a name and arity merged into one (the axioms of any of them,
the union of their strategies), every variable of sort `U` (renamed after
its sort when a statement has two variables of one name), memberships
dropped, and a membership condition `t : s` turned into `Z := t`, with `Z`
fresh: `t` is still evaluated, its sort not tested. `BOOL`'s polymorphic
built-ins become operators with equations that rewrite at least as Maude
does, `if_then_else_fi` with Maude's strategy for it. Conditional
memberships are refused. The result is flat. Every rewrite of `M` is one of
the result, so the termination of the result implies `M`'s.

```maude
fmod EVEN-B is
  sorts Even Nat .
  subsort Even < Nat .
  op 0 : -> Even [ctor] .
  op s_ : Nat -> Nat [ctor] .
  op half : Nat -> Nat .
  var N : Nat .
  mb 0 : Even .
  eq half(0) = 0 .
  ceq half(s s N) = s half(N) if N : Even .
  eq half(s N) = if N == 0 then 0 else half(N) fi [owise] .
endfm
make EVEN-B-NS is NOSORTS[EVEN-B] endm
```

```maude
fmod EVEN-B-NS is
  sort U .
  op 0 : -> U [ctor] .
  op _==_ : U U -> U [prec 41 gather (E E)] .
  ...
  op if_then_else_fi : U U U -> U [strat (1 0) prec 0 gather (& & &)] .
  op s_ : U -> U [ctor prec 15 gather (E)] .
  ...
  eq X:U == Y:U = false .
  eq X:U == Y:U = true .
  ...
  eq half(0) = 0 .
  eq half(s N:U) = if N:U == 0 then 0 else half(N:U) fi [owise] .
  eq if false then X:U else Y:U fi = Y:U .
  eq if true then X:U else Y:U fi = X:U .
  ceq half(s s N:U) = s half(N:U) if Z1-MB:U := N:U .
endfm
```

(`BOOL`'s `_and_`, `_or_`, ... and their equations are there too, on `U`.)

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

An equality condition `u = v` one of whose sides has no defined symbol (no
operator at the top of a left side, no built-in) is tested by matching, as
`v := u`: its normal form must be that side. Any other equality, and any
membership condition, is not tested by the unraveled equations: they rewrite
in more cases, so their termination implies that of `M`. The result is for
termination analysis, not for evaluation.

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
(apply `ID-REMOVE` first), nor operators with the `iter` attribute.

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
