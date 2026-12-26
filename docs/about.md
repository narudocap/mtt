# About MTT

## From MTT 1.5 to MTT 2.0

MTT, the Maude Termination Tool (Durán, Lucas and Meseguer, *MTT: The Maude
Termination Tool*, IJCAR 2008), proved the termination of Maude modules by
transforming them, with transformations that preserve termination downwards,
into rewrite systems that AProVE or MU-TERM could read, and asking them. Its
last version, 1.5, ran on Full Maude as part of MFE, the Maude Formal
Environment ([its page](https://maude.lcc.uma.es/MTT/)).

MTT 1.5 stopped working when MFE did (MFE 3.1 does not run on the current
Maude). MTT 2.0 rebuilds it: the transformations are Maude module
transformers (`RL2EQ`, `ID-REMOVE`, `NOSORTS`, `MB2OS`, `OS2U`, `UNRAVEL`) that can be
applied and tested one by one; Python builds the problems and calls AProVE
and MU-TERM. Where MTT 1.5 followed the path of transformations the user
chose, MTT 2.0 follows every feasible one in parallel, and the fastest proof
is the answer.

| | MTT 1.5 | MTT 2.0 |
|---|---|---|
| runs as | Full Maude / MFE commands | a Python program; the transformations are module transformers |
| equations and rules | both, or the equations only | the equations, or both (`--all`) |
| memberships | some paths | dropped (`NOSORTS`) or predicates (`MB2OS`) |
| conditions | kept, or unraveled | both, in parallel |
| A, C, AC, identity | A without C not handled | all (identities removed by `ID-REMOVE`) |
| strategies | context-sensitive rewriting | innermost, innermost context-sensitive and context-sensitive, when sound |
| `owise`, `BOOL`'s built-ins | no | yes |
| path | chosen by the user | all in parallel; or chosen (`--routes`) |
| result | yes/no/maybe and the tool's proof | `YES` with the route, tool and proof; `NO` when the module is already a rewrite system; or `UNKNOWN` |

## Related tools

MTA
: the Maude Termination Assistant, in MFE, *checks* a given order: an AC-RPO
  or a linear polynomial interpretation written as `metadata` attributes.
  The `POLY` transformer (in the collection of module transformers) finds
  such interpretations.

NuITP
: the inductive theorem prover, checks a given RPO (`check rpo`), written as
  `rpo` and `metadata "lex (...)"` attributes, and uses it to orient its
  lemmas. The `RPO` transformer (in the collection of module transformers)
  finds such orders.

## References

- F. Durán, S. Lucas, J. Meseguer. *MTT: The Maude Termination Tool (System
  Description).* IJCAR 2008, LNCS 5195, pp. 313–319.
- S. Lucas, J. Meseguer. *Operational termination of membership equational
  programs: the order-sorted way.* WRLA 2008.
- R. Gutiérrez, S. Lucas. *mu-term: Verify termination properties
  automatically (system description).* IJCAR 2020.
- A. Rubio. *A fully syntactic AC-RPO.* Information and Computation, 2002.
