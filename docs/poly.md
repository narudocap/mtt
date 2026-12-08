# POLY: polynomial interpretations for MTA

`POLY[M]` searches for a polynomial interpretation over the naturals in which
every equation of `M` decreases, and writes it as MTA's attributes:
`metadata "a1 ... an a0"` for `[f](x1, ..., xn) = a1 x1 + ... + an xn + a0`.
MTA's `check-poly` can then check the proof. `POLY[M](nonlinear)` allows
nonlinear interpretations, which only our own checker checks.

## Running it

{src}`poly/poly-transformer.maude`, on the Maude with Maude-SE and Yices with
MCSAT. For {src}`examples/poly/even-odd.maude`:

```maude
load ../../poly/poly-transformer.maude
set include BOOL off .
fmod EVEN-ODD is ... endfm
make EVEN-ODD-POLY is POLY[EVEN-ODD] endm
show all EVEN-ODD-POLY .
```

    cd examples/poly
    env -u MAUDE_LIB $MAUDE_SE even-odd.maude

## What it gives

```
Advisory: "even-odd.maude", line 22 (make EVEN-ODD-POLY): POLY: interpretation
    over the naturals >= 3: [0] = 4, [False] = 6, [True] = 6, [even] = 2*x1 +
    1, [odd] = 2*x1 + 1, [s_] = 2*x1 + 1
```

```maude
fmod EVEN-ODD-POLY is
  sorts Bool Nat .
  op 0 : -> Nat [ctor metadata "4"] .
  op False : -> Bool [ctor metadata "6"] .
  op True : -> Bool [ctor metadata "6"] .
  op even : Nat -> Bool [metadata "2 1"] .
  op odd : Nat -> Bool [metadata "2 1"] .
  op s_ : Nat -> Nat [ctor prec 15 gather (E) metadata "2 1"] .
  eq [e0] : even(0) = True .
  eq [e1] : even(s N:Nat) = odd(N:Nat) .
  eq [e2] : odd(0) = False .
  eq [e3] : odd(s N:Nat) = even(N:Nat) .
endfm
```

As for `RPO`, equations not proved are named in advisories.

## Checking it with MTA

In MFE, with the result saved (`show all`) and loaded: `select tool MTA .`
and `check-poly EVEN-ODD-POLY .`. Nonlinear interpretations, and
interpretations followed by an RPO, are checked by our checker only.

## poly.py and POLY+RPO

{src}`poly/poly.py` runs the same search from Python, and also `POLY+RPO`
(mode `poly-rpo`): interpretations remove the equations they prove, in rounds,
and `RPO` gets the rest.

    poly/.venv/bin/python poly/poly.py FILE MODULE [--mode poly|poly-rpo]
        [--shape linear|nonlinear] [--min auto|N] [--max K] [--timeout S]
        [--solver z3|yices|cvc5] [--json]

As `RPO[M]`, `poly.py` first replaces memberships by membership predicates
(`MB2OS`) and then removes identity attributes (`ID-REMOVE`), when the module
has them (`steps` in its result): the interpretation is searched for, and
judged, on the identity equations (`f(e, X) = X`) and the variants of the
equations, which Maude rewrites with, and proves the termination of the
module modulo its identities. Interpreting the identities directly
(`[f](e, x) = x`) would force `[e] = 0` and no constant part in `[f]`: it
proves almost nothing (on the test modules with identities, none of the
equations that `ID-REMOVE` lets it prove), and the RPO of `POLY+RPO` does
not handle identities.

:::{note}
There is no time limit per solver call inside Maude: MCSAT does not stop at
the limit of a call. On hard problems, `POLY[M]` may run for a long time;
`poly.py --timeout` limits it from outside.
:::
