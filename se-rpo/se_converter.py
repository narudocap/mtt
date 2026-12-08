"""SeZ3Converter: Maude-SE's Z3 converter (maudeSE/converter/z3.py), with a
direct translation of the operators SE-RPO's formulas use and a cache of the
definitions across calls.

Maude-SE converts the whole formula from Maude to z3, in Python, on every
smtCheck call, and that, not z3, takes most of the time (QUICKSORT: 17 s of
conversion, 0.7 s of solving, over 18 calls). Every call of one problem
shares the definitions G_k === ..., E_i === ..., C_i === ...; each has its
own variable on the left, so the definition is cached under that variable
and the hash of the Maude term (one cache per process: se-rpo.py solves one
problem per process, or clears it with clear_cache()). Everything else is
converted as Maude-SE's converter does it (term2dag, for the models, is
Maude-SE's own).
"""
import os
import z3
import maudeSE
from maudeSE.decorators import converter
from maudeSE.util import load_class_from_file

_Base = load_class_from_file(os.path.join(os.path.dirname(maudeSE.__file__), 'converter/z3.py'),
                             'Z3Converter').__wrapped__

_DEFS = {}
_VARS = {}


def clear_cache():
    _DEFS.clear()


_BIN = {
    '_and_': z3.And, '_or_': z3.Or, '_implies_': z3.Implies,
    '_>_': lambda a, b: a > b, '_<_': lambda a, b: a < b,
    '_>=_': lambda a, b: a >= b, '_<=_': lambda a, b: a <= b,
    '_+_': lambda a, b: a + b, '_===_': lambda a, b: a == b, '_=/==_': lambda a, b: a != b,
}


@converter
class SeZ3Converter(_Base):
    def dag2term(self, t):
        if t.isVariable():
            name, sort = t.getVarName(), str(t.getSort())
            v = _VARS.get((name, sort))
            if v is None:
                if sort == 'Integer':
                    v = z3.Int(name)
                elif sort == 'Boolean':
                    v = z3.Bool(name)
                else:
                    return super().dag2term(t)
                _VARS[(name, sort)] = v
            return v
        sym = str(t.symbol())
        if sym == '_===_':
            a, b = list(t.arguments())
            if a.isVariable():
                key = (a.getVarName(), t.hash())
                e = _DEFS.get(key)
                if e is None:
                    e = _DEFS[key] = (self.dag2term(a) == self.dag2term(b))
                return e
        f = _BIN.get(sym)
        if f is not None:
            a, b = list(t.arguments())
            return f(self.dag2term(a), self.dag2term(b))
        if sym == 'not_':
            return z3.Not(self.dag2term(next(iter(t.arguments()))))
        if sym == '_?_:_':
            c, a, b = list(t.arguments())
            return z3.If(self.dag2term(c), self.dag2term(a), self.dag2term(b))
        if sym == 'true':
            return z3.BoolVal(True)
        if sym == 'false':
            return z3.BoolVal(False)
        return super().dag2term(t)


# ---------------------------------------------------------------------------
# The connector: Maude-SE's Z3 connector (maudeSE/connector/z3.py), except
# that the model it returns keeps only the variables SE-RPO reads (P_i, L_j,
# E_i, C_i): Maude-SE converts every assignment of the model back to Maude
# (the comparisons G_k and the covers are most of them), which took half of
# the time.
# ---------------------------------------------------------------------------

from maudeSE.maude import Connector, sat, unsat, unknown
from maudeSE.decorators import connector

KEEP = ('P', 'L', 'E', 'C')


@connector
class SeZ3Connector(Connector):
    def __init__(self, converter, logic=None):
        super().__init__()
        self._c = converter
        self._s = z3.SolverFor('QF_LIA' if logic is None else logic)

    def check_sat(self, consts):
        for c in consts:
            self._s.add(c)
        r = self._s.check()
        return sat if r == z3.sat else unsat if r == z3.unsat else unknown

    def push(self):
        self._s.push()

    def pop(self):
        self._s.pop()

    def reset(self):
        self._s.reset()

    def add_const(self, acc, cur):
        return cur if acc is None else z3.And(acc, cur)

    def simplify(self, term):
        return z3.simplify(term)

    def subsume(self, subst, prev, acc, cur):
        raise Exception('SE-RPO does not use smt-search')

    def get_model(self):
        m = self._s.model()
        return [(d, m[d]) for d in m.decls() if d.name()[0] in KEEP and d.name()[1:].isdigit()]

    def set_logic(self, logic):
        self._s = z3.SolverFor(logic)

    def get_converter(self):
        return self._c
