# Testing

    ./run-tests.sh          # the suites that run on the stock Maude
    ./run-tests.sh --se     # also POLY and SE-RPO, on the Maude with Maude-SE

{src}`run-tests.sh` runs every `*-test/*-test.maude` and
`*-test/*/*-test.maude` with `MAUDE_LIB` unset; every reduction must give
`true`. The Maudes are the settings `MAUDE` and `MAUDE_SE` ([installation](installation.md); see the top of the
script).

| Suite | What it tests |
|---|---|
| {src}`rpo-test/` | `RPO`: the encoding (`rpo-test.maude`), cases (`rpo-cases-test.maude`), the search (`rpo-search-test.maude`), instances, ties, soundness, and the examples of the Maude manual (`examples/`) |
| {src}`unravel-test/`, {src}`mb2os-test/`, {src}`os2u-test/`, {src}`id-remove-test/` | each transformer |
| {src}`poly/poly-transformer-test/` | `POLY[M]`: each result's metadata read back as an interpretation and checked |
| {src}`se-rpo/se-rpo-test.maude` | `SE-RPO`: the orders found, replayed without the solver; written by `se-rpo-test.py` |

`se-rpo-test.py` regenerates `se-rpo-test.maude` by running `se-rpo.py` on the
Nipkow specifications, a few modules of its own and nine TPDB problems
({src}`se-rpo/tpdb-samples/`).
