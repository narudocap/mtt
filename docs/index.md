# MTT 2.0: the Maude Termination Tool

MTT proves that the equations of a Maude functional module terminate. That
proof is what the other tools for Maude assume: Church–Rosser checkers check
confluence under the assumption that the equations terminate, and NuITP, the
inductive theorem prover, uses equations and lemmas as rewrite rules only when
they decrease in an order that makes them terminate.

Version 2.0 rebuilds the ideas of MTT 1.5 as Maude **module transformers**,
which can be applied, composed and tested one by one, and adds what MTT 1.5
did not have: it *finds* orders itself and writes them into the module.

| Tool | What it gives | Who can use the result |
|---|---|---|
| [`RPO[M]`](rpo.md) | a recursive path ordering, as `rpo N` and `metadata "lex (...)"` attributes | NuITP, as it is |
| [`SE-RPO[M]`, `se-rpo.py`](#se-rpo) | the same, with the order of the SMT solver's model | NuITP |
| [`POLY[M]`, `poly.py`](poly.md) | a polynomial interpretation, as MTA's `metadata "a1 ... an a0"`; `POLY+RPO` | MTA, for linear ones |
| [`termination.py`](external.md) | AProVE's or MU-TERM's answer and proof | a `YES` proves termination |

The answers are of decreasing use: an RPO that NuITP uses, an interpretation
that MTA checks, a `YES` from an external tool. [`mtt.py`](mtt.md) tries them
in that order, and stops at the first proof:

    python3 mtt.py FILE MODULE

```{toctree}
:maxdepth: 2
:caption: Contents

installation
getting-started
mtt
rpo
poly
external
transformers
examples
testing
about
```
