# Examples

Each example is a Maude file to run from its own folder (with `MAUDE_LIB`
unset), or, for the external tools, a module given to `termination.py`.

| File | Tool | What it shows |
|---|---|---|
| {src}`examples/rpo/even-odd.maude` | `RPO` | the first example: an RPO for `even` and `odd` |
| {src}`examples/rpo/rpo-demo.maude` | `RPO` | NuITP's Booleans and naturals; given `rpo` numbers guide the choice |
| {src}`examples/rpo/rpo-nat-ac.maude` | `RPO` | associative and commutative `_+_` and `_*_` |
| {src}`examples/se-rpo/even-odd.maude` | `SE-RPO` | the order of the solver's model (Maude with Maude-SE) |
| {src}`examples/poly/even-odd.maude` | `POLY` | a linear interpretation, as MTA's attributes (Maude with Maude-SE and MCSAT) |
| {src}`examples/external/swap-ren.maude` | `termination.py` | a module no RPO and no polynomial proves; AProVE does |
| {src}`examples/external/even-odd-mb.maude` | `termination.py` | a subsort, a membership and a conditional equation: `MB2OS`, `OS2U`, oriented conditions |
| {src}`examples/transformers/transformers.maude` | `UNRAVEL`, `MB2OS`, `ID-REMOVE`, `OS2U` | each transformer on its own |

The test suites (see [Testing](testing.md)) have many more modules: the
specifications of Nipkow's *Functional Data Structures* in
{src}`rpo-test/specs/`, and the examples of the Maude manual in
{src}`rpo-test/examples/`.
