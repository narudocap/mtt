# Getting started

## The workflow

    python3 mtt.py FILE MODULE

runs the whole workflow below, step after step, until one proves the module
([Running MTT](mtt.md)). By hand, for a functional module `M` whose equations
should terminate:

1. **Out of scope.** `owise` equations and built-in operators with arguments
   (those of `BOOL`, unless `set include BOOL off`, and of `NAT`, `INT`,
   `STRING`, …) have no termination-preserving transformation, and every tool
   rejects such a module. Use, for instance, NuITP's Booleans and naturals
   instead of the built-in ones.
2. **An RPO first:** `make M-RPO is RPO[M] endm` ([RPO](rpo.md)). If it proves
   every equation, the result is the proof, and NuITP can use it.
3. **Polynomials:** `make M-POLY is POLY[M] endm`, or `poly.py` in mode
   `poly-rpo` ([POLY](poly.md)). A linear interpretation can be checked by MTA.
4. **External tools:** `termination.py` transforms the module for AProVE and
   MU-TERM and asks both ([external tools](external.md)). A `YES` proves
   termination.

Memberships are handled by every route (`RPO` and `POLY` replace them by
membership predicates first, with `MB2OS`; `termination.py` too), and so are
matching conditions (unraveled first, with `UNRAVEL`).

An answer that proves some equations but not all is still useful: the
equations not proved are named, and an RPO that contradicts none of them is
given, so that they can be proved otherwise, or changed.

## A first example

    python3 mtt.py examples/rpo/even-odd.maude EVEN-ODD --out results

```
MTT 2.0: EVEN-ODD in examples/rpo/even-odd.maude
  scope     ok             4 equations, no memberships, no identities, no assoc/comm (0.2 s)
  rpo       proved         every equation decreases in the RPO written into EVEN-ODD-RPO (0.1 s)
      written: results/EVEN-ODD.rpo.maude
answer: YES: the equations of EVEN-ODD terminate (proved by rpo)
```

The same, by hand:

{src}`examples/rpo/even-odd.maude`:

```maude
load ../../rpo.maude

set include BOOL off .

fmod EVEN-ODD is
  sorts Nat Bool .
  op 0 : -> Nat [ctor] .
  op s_ : Nat -> Nat [ctor] .
  ops True False : -> Bool [ctor] .
  ops even odd : Nat -> Bool .
  var N : Nat .
  eq [e0] : even(0) = True .
  eq [e1] : even(s N) = odd(N) .
  eq [e2] : odd(0) = False .
  eq [e3] : odd(s N) = even(N) .
endfm

make EVEN-ODD-RPO is RPO[EVEN-ODD] endm
show all EVEN-ODD-RPO .
```

    cd examples/rpo
    env -u MAUDE_LIB $MAUDE even-odd.maude

gives

```maude
fmod EVEN-ODD-RPO is
  sorts Bool Nat .
  op 0 : -> Nat [ctor rpo 2] .
  op False : -> Bool [ctor rpo 0] .
  op True : -> Bool [ctor rpo 1] .
  op even : Nat -> Bool [rpo 3] .
  op odd : Nat -> Bool [rpo 4] .
  op s_ : Nat -> Nat [ctor prec 15 gather (E) rpo 5] .
  eq [e0] : even(0) = True .
  eq [e1] : even(s N:Nat) = odd(N:Nat) .
  eq [e2] : odd(0) = False .
  eq [e3] : odd(s N:Nat) = even(N:Nat) .
endfm
```

No message: every equation decreases in the RPO the `rpo` attributes define,
so the equations of `EVEN-ODD` terminate. Loading `rpo.maude` also prints a
few advisories about `MAP` imports, which can be ignored.
