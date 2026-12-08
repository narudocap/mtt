# About MTT

## From MTT 1.5 to MTT 2.0

MTT, the Maude Termination Tool (Durán, Lucas and Meseguer, *MTT: The Maude
Termination Tool*, IJCAR 2008), proved the termination of Maude modules by
transforming them, with transformations that preserve termination downwards,
into rewrite systems that AProVE or MU-TERM could read, and asking them. Its
last version, 1.5, ran on Full Maude as part of MFE, the Maude Formal
Environment; its sources are in {src}`oldies/mtt-1.5/`.

MTT 2.0 keeps that route, with the transformations rebuilt as Maude module
transformers (`ID-REMOVE`, `MB2OS`, `OS2U`, `UNRAVEL`) that can be applied and
tested one by one, and AProVE and MU-TERM called in parallel. And it adds
what MTT 1.5 did not do: it *finds* orders (an RPO, a polynomial
interpretation) and writes them into the module, where NuITP and MTA can use
or check them.

| | MTT 1.5 | MTT 2.0 |
|---|---|---|
| runs as | Full Maude / MFE commands | module transformers; Python drivers |
| equations / rules | both, as rules | equations |
| memberships | some paths | yes (`MB2OS`) |
| conditions | yes | yes; matching conditions unraveled |
| A, C, AC, identity | A without C not handled | all |
| strategies | context-sensitive rewriting | innermost, when sound (MU-TERM) |
| order | found by the external tool | found: RPO, polynomials; else external tools |
| result | yes/no/maybe and the tool's proof | the module with the order; or the tool's answer and proof |

## Related tools

MTA
: the Maude Termination Assistant, in MFE, *checks* a given order: an AC-RPO
  or a linear polynomial interpretation written as `metadata` attributes.
  `POLY` writes its linear interpretations in MTA's format.

NuITP
: the inductive theorem prover, checks a given RPO (`check rpo`), written as
  `rpo` and `metadata "lex (...)"` attributes, and uses it to orient its
  lemmas. `RPO` writes its orders in that format.

## References

- F. Durán, S. Lucas, J. Meseguer. *MTT: The Maude Termination Tool (System
  Description).* IJCAR 2008, LNCS 5195, pp. 313–319.
- S. Lucas, J. Meseguer. *Operational termination of membership equational
  programs: the order-sorted way.* WRLA 2008.
- R. Gutiérrez, S. Lucas. *mu-term: Verify termination properties
  automatically (system description).* IJCAR 2020.
- A. Rubio. *A fully syntactic AC-RPO.* Information and Computation, 2002.
