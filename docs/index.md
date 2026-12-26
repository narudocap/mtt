# MTT 2.0: the Maude Termination Tool

MTT proves that the equations of a Maude module terminate, and, for a system
module, its equations and rules together. That proof is what other tools
for Maude assume: Church–Rosser checkers check confluence assuming that the
equations terminate, narrowing and NuITP, the inductive theorem prover, are
complete or sound only for terminating equations, and so on.

Termination tools such as AProVE and MU-TERM prove the termination of term
rewriting systems: unsorted, and either conditional or modulo axioms, but
not both. A Maude module is more: sorts, subsorts and memberships,
conditional equations and rules, associativity, commutativity and identity
axioms, evaluation strategies. MTT takes the module, with **module
transformers** that preserve termination downwards (if the result
terminates, the module does), to rewrite systems that the tools read, in the
format of the Termination Problems Database (TPDB), and asks them.

There are several ways to get there: the sorts can be forgotten or put into
the names of the operators, the conditions kept or unraveled, Maude's
evaluation strategy used or not. MTT 1.5 followed one of them, which the
user chose; MTT 2.0 builds all those that apply to the module, and runs the
tools on all of them in parallel. The first `YES` wins:

    python3 mtt.py FILE MODULE

```{toctree}
:maxdepth: 2
:caption: Contents

installation
getting-started
mtt
routes
transformers
examples
testing
about
```
