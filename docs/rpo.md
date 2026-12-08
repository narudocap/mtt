# RPO: an order for NuITP

`RPO[M]` searches for a recursive path ordering (RPO) in which every equation
of `M` decreases, and writes it into `M` as attributes: `rpo N` on every
operator (the precedence) and `metadata "lex ( ... )"` or `metadata "mul"` on
the operators that need a status. The search is an SMT problem (Yices2,
through Maude's `metaCheck`). The ordering is Rubio's AC-RPO with NuITP's
additions, so NuITP's `check rpo` accepts the result.

## Running it

Load {src}`rpo.maude` (it loads `unravel.maude`, `mb2os.maude` and
`id-remove.maude`), then the
module, and apply the transformer:

```maude
load rpo.maude
set include BOOL off .
fmod EVEN-ODD is ... endfm
make EVEN-ODD-RPO is RPO[EVEN-ODD] endm
show all EVEN-ODD-RPO .
```

`RPO` takes no options. It can be used wherever a module expression can:
`pr RPO[M] .` imports the transformed module.

## What it gives

The module with an `rpo N` attribute on every operator; its equations are not
changed. For {src}`examples/rpo/even-odd.maude`, see
[Getting started](getting-started.md#a-first-example).

Numbers already in the module are replaced; they only guide the choice among
equally good orders. The result keeps the structure of `M`: each import
`pr ME .` becomes `pr RPO('%rpo Q)[ME] .`, with the attributes of the
operators of `ME` in the options `Q`, so that the whole hierarchy is numbered
consistently.

## The three verdicts

Proved
: every equation decreases; no message. The module terminates.

An order, some equations not proved
: the module is given, with an advisory naming each equation that the order
  neither proves nor contradicts, which other methods may prove:

  ```
  Advisory: RPO: the order does not prove this equation decreasing (l > r),
      and does not contradict it (r >= l); other methods may prove it:
  Advisory:   [comm-f] f(X:S, Y:S) = f(Y:S, X:S)
  ```

No order
: every order contradicts some equation; the `make` fails, and a warning
  names the equations the best order contradicts:

  ```
  Warning: RPO: no order given: the best order found contradicts this
      equation (r >= l, or a condition side >= l), which no extension of
      it can orient:
  Advisory:   [ren] r(n(X:S)) = n(r(sw(X:S)))
  ```

## Identities

An RPO cannot handle identity attributes (`id:`, `left-id:`, `right-id:`):
with `f(X, e) = X` modulo the identity and `f(X, e) > X` by the subterm
property, no RPO is compatible with them (Rubio's AC-RPO handles
associativity and commutativity only). So when the module has identities,
`RPO` first applies `ID-REMOVE` (see {doc}`transformers`), as MTT always did: the
order is searched for, and judged, on the identity equations and the
variants of the equations, and then written into `M`, which keeps its
identities. A module without identities, or one already transformed by
`ID-REMOVE`, is not touched (the test is a scan of the attributes).

The identity elements stay *unities* in that module, below every other
operator, as in NuITP. A variable is above a unity whose sort is not below the
variable's: the variant `len(E) = s len(nil)` of `len(E L) = s len(L)` (with
`__` associative with identity `nil`, and `E` an element) needs `E > nil`,
which holds for every element `E` can be. This comparison is only valid for
ground instances, so when it is used, the result proves termination on ground
terms, which is what a functional module and NuITP need. The MTT report gives
the definition and its justification.

The variants are what Maude really rewrites with. With `op _+_ [assoc comm
id: 0]`, the equation `s M + N = s (M + N)` also applies to `s M` itself
(`N := 0`), giving `s M = s M`: Maude rewrites `s 0` forever. An equation with
equal sides counts as contradicted, so `RPO` gives no order; the usual
definition `s M + s N = s s (M + N)` has no such variant.

Other advisories say when the identities were removed (`ID-REMOVE`; the
equations they name may be variants), when memberships were replaced by
predicates (`MB2OS`),
when conditional equations were unraveled (`UNRAVEL`), and when the order
makes some operators equivalent (equal numbers, only when that proves more
equations than every total precedence); warnings say why a module is not
handled (`owise`, built-ins, a variable left side, a bound-parameter import).

## Using the result in NuITP

NuITP's `set module` needs a hierarchy of plain `protecting` imports, which
the structured result is not (its imports are `RPO(...)[...]`). Give NuITP the
flattened module (`show all M-RPO .`, saved as a file), or copy the attributes
into the source.

Three kinds of results are not accepted by NuITP's present `check rpo`, and
the transformer says so: equal numbers (equivalent operators),
`metadata "mul"`, and a constructor above a defined operator.

## Parameterized modules

An instance (`RPO[LIST{Nat}]`) is transformed as any module. A module that
imports an expression with bound parameters (`LIST{X}` in
`BIN{X :: TRIV}`) is not, since `RPO[LIST{X}]` is not a valid module
expression: apply `RPO` to an instance.

## More examples

- {src}`examples/rpo/rpo-demo.maude`: NuITP's Booleans and naturals, with given
  numbers that guide the choice.
- {src}`examples/rpo/rpo-nat-ac.maude`: naturals with associative and
  commutative `_+_` and `_*_`.

(se-rpo)=
## SE-RPO and se-rpo.py

`SE-RPO[M]` ({src}`se-rpo/se-rpo-transformer.maude`, on the Maude with
Maude-SE) gives the same kind of result as `RPO[M]`, with the order the
solver's model gives instead of the one `RPO`'s preference order chooses; it
asks the solver far fewer questions. For {src}`examples/se-rpo/even-odd.maude`:

    cd examples/se-rpo
    env -u MAUDE_LIB $MAUDE_SE even-odd.maude

```maude
fmod EVEN-ODD-SE-RPO is
  sorts Bool Nat .
  op 0 : -> Nat [ctor rpo 5] .
  op False : -> Bool [ctor rpo 3] .
  op True : -> Bool [ctor rpo 4] .
  op even : Nat -> Bool [rpo 0] .
  op odd : Nat -> Bool [rpo 1] .
  op s_ : Nat -> Nat [ctor prec 15 gather (E) rpo 2] .
  ...
endfm
```

A different numbering, also a proof: the solver's model fixes the order, not
`RPO`'s preference among equally good ones.

`se-rpo.py` does the same from Python:

    se-rpo/.venv/bin/python se-rpo/se-rpo.py FILE MODULE [--solver z3|yices]
        [--order pref|model] [--rounds N] [--out RESULT.maude] [--json]

It prints the number of equations, those not proved and contradicted, the
advisories, the solver calls and the order; `--out` writes a Maude file that
rebuilds the result without the solver. Like `RPO[M]`, it applies `MB2OS`,
`ID-REMOVE` and `UNRAVEL` first, when the module needs them, and gives the
same advisories. With `--order pref` (the default) the order is `RPO`'s.
