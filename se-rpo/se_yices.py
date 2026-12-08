"""SeYicesConverter, SeYicesConnector: Maude-SE's Yices2 converter and
connector (maudeSE/converter/yices.py, maudeSE/connector/yices.py) with the
same changes as se_converter.py makes to the Z3 ones, so that SE-RPO's runs
on Z3 and on Yices differ only in the solver:
  - a direct translation of the operators of SE-RPO's formulas;
  - the definitions (G_k === ..., and the whole formula, Base === F) cached
    under their variable and the hash of the Maude term, across the calls of
    one problem (clear_cache() between problems);
  - the model restricted to the variables SE-RPO reads (P_i, L_j, E_i, C_i).
A Yices term is a pair (term, type), as in Maude-SE's converter. The
variables are created once per name (Yices binds a name to the last term
created with it, so the cached definitions and the new constraints must
share them).
"""
import os
import maudeSE
from yices import Terms, Types, Config, Context, Model, Status
from maudeSE.maude import Connector, sat, unsat, unknown
from maudeSE.decorators import converter, connector
from maudeSE.util import load_class_from_file

_Base = load_class_from_file(os.path.join(os.path.dirname(maudeSE.__file__), 'converter/yices.py'),
                             'YicesConverter').__wrapped__

_DEFS = {}
_VARS = {}


def clear_cache():
    _DEFS.clear()


def _bool(t):
    return t, Types.bool_type()


_BOOL2 = {
    '_implies_': Terms.implies, '_===_': Terms.eq, '_=/==_': Terms.neq,
    '_>_': Terms.arith_gt_atom, '_<_': Terms.arith_lt_atom,
    '_>=_': Terms.arith_geq_atom, '_<=_': Terms.arith_leq_atom,
}


@converter
class SeYicesConverter(_Base):
    def dag2term(self, t):
        if t.isVariable():
            name, sort = t.getVarName(), str(t.getSort())
            v = _VARS.get((name, sort))
            if v is None:
                if sort == 'Integer':
                    ty = Types.int_type()
                elif sort == 'Boolean':
                    ty = Types.bool_type()
                else:
                    return super().dag2term(t)
                v = _VARS[(name, sort)] = (Terms.new_uninterpreted_term(ty, name), ty)
            return v
        sym = str(t.symbol())
        if sym == '_===_':
            a, b = list(t.arguments())
            if a.isVariable():
                key = (a.getVarName(), t.hash())
                e = _DEFS.get(key)
                if e is None:
                    e = _DEFS[key] = _bool(Terms.eq(self.dag2term(a)[0], self.dag2term(b)[0]))
                return e
        if sym == '_and_' or sym == '_or_':
            a, b = list(t.arguments())
            f = Terms.yand if sym == '_and_' else Terms.yor
            return _bool(f([self.dag2term(a)[0], self.dag2term(b)[0]]))
        f = _BOOL2.get(sym)
        if f is not None:
            a, b = list(t.arguments())
            return _bool(f(self.dag2term(a)[0], self.dag2term(b)[0]))
        if sym == '_+_':
            a, b = list(t.arguments())
            return Terms.add(self.dag2term(a)[0], self.dag2term(b)[0]), Types.int_type()
        if sym == 'not_':
            return _bool(Terms.ynot(self.dag2term(next(iter(t.arguments())))[0]))
        if sym == '_?_:_':
            c, a, b = list(t.arguments())
            a2 = self.dag2term(a)
            return Terms.ite(self.dag2term(c)[0], a2[0], self.dag2term(b)[0]), a2[1]
        if sym == 'true':
            return _bool(Terms.true())
        if sym == 'false':
            return _bool(Terms.false())
        return super().dag2term(t)


KEEP = ('P', 'L', 'E', 'C')


@connector
class SeYicesConnector(Connector):
    def __init__(self, converter, logic=None):
        super().__init__()
        self._c = converter
        self._new('QF_LIA' if logic is None else logic)

    def _new(self, logic):
        self._cfg = Config()
        self._cfg.default_config_for_logic(logic)
        self._ctx = Context(self._cfg)

    def __del__(self):
        ctx = getattr(self, '_ctx', None)
        if ctx is not None and ctx.context is not None:
            ctx.dispose()
        cfg = getattr(self, '_cfg', None)
        if cfg is not None and cfg.config is not None:
            cfg.dispose()

    def check_sat(self, consts):
        self._ctx.assert_formulas([c for c, _ in consts])
        r = self._ctx.check_context()
        return sat if r == Status.SAT else unsat if r == Status.UNSAT else unknown

    def push(self):
        self._ctx.push()

    def pop(self):
        self._ctx.pop()

    def reset(self):
        self._ctx.reset_context()

    def add_const(self, acc, cur):
        if acc is None:
            return cur
        body = Terms.yand([acc[0], cur[0]])
        return body, Types.bool_type()

    def simplify(self, term):
        return term

    def subsume(self, subst, prev, acc, cur):
        raise Exception('SE-RPO does not use smt-search')

    def get_model(self):
        m = Model.from_context(self._ctx, 1)
        pairs = []
        for (name, sort), (v, ty) in _VARS.items():
            if name[0] in KEEP and name[1:].isdigit():
                try:
                    pairs.append(((v, ty), (m.get_value_as_term(v), ty)))
                except Exception:      # a variable of another problem
                    pass
        m.dispose()
        return pairs

    def set_logic(self, logic):
        self._ctx.dispose()
        self._cfg.dispose()
        self._new(logic)

    def get_converter(self):
        return self._c
