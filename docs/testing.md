# Testing

    ./run-tests.sh

{src}`run-tests.sh` runs every `tests/*-test/*-test.maude` with `MAUDE_LIB`
unset; every reduction must give `true`. The Maude is the setting `MAUDE`
([installation](installation.md)).

| Suite | What it tests |
|---|---|
| {src}`tests/unravel-test/` | `UNRAVEL`: matching conditions, equalities tested by matching, `UNRAVEL(all)` |
| {src}`tests/mb2os-test/` | `MB2OS`: memberships and membership conditions as predicates |
| {src}`tests/os2u-test/` | `OS2U`: the sorts in the names of the operators |
| {src}`tests/id-remove-test/` | `ID-REMOVE`: the variants of the equations modulo identities |
| {src}`tests/nosorts-test/` | `NOSORTS`: one sort, overloading merged, memberships dropped, `BOOL`'s built-ins |

The examples ([Examples](examples.md)) check `mtt.py` and the tools: each
says, in its header, the answer it gives.
