# External tools: termination.py

When no RPO and no polynomial interpretation proves a module, a termination
tool may, with techniques MTT does not implement (dependency pairs first).
{src}`backends/termination.py` takes the module, with the transformers it
needs, to what AProVE and MU-TERM read, the (old) TPDB format, and asks them
in parallel. This is MTT 1.5's route, with its transformations rebuilt as
module transformers.

## Running it

`mtt.py` runs it as its last step (`external`), with the tools available;
by itself:

    cd backends
    ../poly/.venv/bin/python termination.py FILE MODULE
        [--tools aprove,muterm,muterm-web] [--timeout S] [--keep DIR]
        [--innermost] [--json]

`--tools`
: the tools, run in parallel; the first `YES` or `NO` wins and the others are
  stopped. `aprove` (default) and `muterm` run locally; `muterm-web` sends the
  problem to MU-TERM's web server, and is only meant to be used on request.

`--timeout S`
: seconds per tool (default 60).

`--keep DIR`
: keeps the TPDB files given to the tools, one per tool.

`--innermost`
: asks for innermost termination, which is Maude's strategy for equations and
  easier to prove, where that is sound (see below).

`--json`
: the result as one JSON object.

## The pipeline

Each step only if needed:

1. `ID-REMOVE`: identity attributes become equations;
2. `MB2OS`: memberships become membership predicates;
3. `OS2U`: sorts go into the names of the operators (the tools have no sorts);
4. `UNRAVEL(all)`: conditional equations become unconditional ones, only when
   the module also has associativity or commutativity axioms (the tools do
   not take conditions and axioms together).

Then the result is written in the TPDB format, with its axioms as
`(THEORY (AC f) (C g) (A h))`, or its conditions as oriented conditions
(`CONDITIONTYPE ORIENTED`): a matching condition `u := v` as `v -> u`, an
equality `u = v` as `u -> v` when `v` has no defined symbol (`v -> u` when only
`u` has none), and otherwise as `u -> Z, v -> Z` with `Z` fresh. See
[the transformers](transformers.md) to apply them one by one.

## What it gives

For {src}`examples/external/swap-ren.maude`, which no RPO and no polynomial
proves:

    ../poly/.venv/bin/python termination.py ../examples/external/swap-ren.maude SWAP-REN

```
module: SWAP-REN
tools: ['aprove']
steps: ['OS2U']
rules: 2
conditional: False
answer: YES
by: aprove
answers: {'aprove': 'YES'}
seconds: 0.75
proof:
YES
...
(0) QTRS
(1) QTRS Reverse [EQUIVALENT, 0 ms]
(2) QTRS
(3) RFCMatchBoundsTRSProof [EQUIVALENT, 0 ms]
(4) YES
```

For {src}`examples/external/even-odd-mb.maude`, with a subsort, a membership
and a conditional equation, asking both tools:

    ../poly/.venv/bin/python termination.py ../examples/external/even-odd-mb.maude EVEN-NAT --tools aprove,muterm

```
module: EVEN-NAT
tools: ['aprove', 'muterm']
steps: ['MB2OS', 'OS2U']
rules: 25
conditional: True
answer: YES
by: aprove
answers: {'aprove': 'YES', 'muterm': 'STOPPED'}
```

The answer:

`YES`
: the module terminates: every transformation preserves termination
  downwards. The proof is the tool's, about the transformed system.

`NO`
: the transformed system does not terminate, which says nothing about the
  module, since the transformations add rewrites.

`MAYBE`, `TIMEOUT`
: unknown.

`STOPPED`
: the tool was stopped because another one answered first.

## Innermost

With `--innermost`, MU-TERM gets the problem with `(STRATEGY INNERMOST)`.
Maude evaluates equations innermost (arguments first) unless a `strat`
attribute says otherwise, so innermost termination is enough. It is only
used when it is sound: `OS2U` is the only step and the module has no subsorts
(then `OS2U` only renames operators), and no operator of the equations has a
`strat` attribute; not with a `THEORY` (MU-TERM does not handle conditions
together with axioms). AProVE gets it only for plain rewrite systems, since it
refuses innermost with conditions or axioms. The result says which tools got
it (`innermost`), or why it was not used.

## The tools

AProVE
: reads plain, AC/C/A, conditional (oriented), context-sensitive or innermost
  problems, but not two of these together; it has no sorts.

MU-TERM
: reads the TPDB format, with oriented (`->`) and join (`-><-`) conditions,
  and innermost together with conditions. Its OBJ/Maude reader, which would
  take order-sorted modules directly, crashes in every available build, so it
  gets TPDB too. {src}`backends/muterm-local.sh` runs it in a container
  (`MUTERM_IMAGE`, `MUTERM_BIN` choose another image or binary).

More details are in {src}`backends/README.md`.
