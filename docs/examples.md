# Examples

Each example is a module to give to `mtt.py` (from the top folder), or, for
{src}`examples/transformers.maude`, a file to run with Maude from
`examples/` (with `MAUDE_LIB` unset).

| File | Module | What it shows |
|---|---|---|
| {src}`examples/swap-ren.maude` | `SWAP-REN` | a module no recursive path ordering and no polynomial interpretation proves; AProVE does |
| {src}`examples/even-odd-mb.maude` | `EVEN-NAT` | a subsort, a membership and a conditional equation: the routes `os2u` (`MB2OS`, `OS2U`, oriented conditions) and `nosorts` |
| {src}`examples/nat-ac.maude` | `NAT-AC` | associative and commutative `_+_` and `_*_`, an identity, conditional equations: only the `+unravel` routes apply |
| {src}`examples/coins.maude` | `COINS`, `COINS-LOOP` | a system module: its equations and rules together (`--all`); `COINS-LOOP`'s rules loop, its equations terminate (the default) |
| {src}`examples/lazy.maude` | `LAZY` | `strat (1 0)`: terminates only under Maude's strategy (`nosorts+innermost+cs`, `nosorts+cs`) |
| {src}`examples/nat-id-loop.maude` | `NAT-ID-LOOP` | an identity that makes an equation loop: every route says `NO`, the answer is `UNKNOWN` |
| {src}`examples/transformers.maude` | | each transformer on its own: `UNRAVEL`, `MB2OS`, `ID-REMOVE`, `OS2U`, `RL2EQ`, `NOSORTS` |

    python3 mtt.py examples/nat-ac.maude NAT-AC -v
    python3 mtt.py examples/coins.maude COINS-LOOP --all
    python3 mtt.py examples/coins.maude COINS-LOOP
