#!/usr/bin/env python3
"""POLY: termination of the equations of a Maude module by a polynomial
interpretation over the naturals, found by SMT solving (Maude-SE, z3), and
POLY+RPO, rule removal by polynomials followed by RPO.

Usage (MAUDE_LIB is unset for both Maudes):
    ../se-rpo/.venv/bin/python poly.py FILE MODULE [--mode poly|poly-rpo]
        [--shape linear|nonlinear] [--min auto|N] [--max K] [--timeout S]
        [--solver z3|yices|cvc5] [--json]
(.venv here has z3, yices with MCSAT and cvc5; ../se-rpo/.venv only z3.)

The interpretation (as MTA, the Maude Termination Assistant, Gutierrez,
Meseguer and Skeirik, WRLA 2018, for --shape linear): every operator f of
arity n gets a polynomial [f] with natural coefficients over the naturals
>= b (b >= 2, an unknown unless --min fixes it):
    [c] = c >= b                                  (constants)
    [f](x1,...,xn) = a1 x1 + ... + an xn + a0     (ai >= 1: strictly monotone)
with a1 = a2 for a comm operator and a1 = a2 = 1 for an assoc one (so that
[f] satisfies the axioms). --shape nonlinear adds d x1 x2 (d >= 0) to binary
operators; for an assoc one, [f] = d x y + e (x + y) + a0 with
e^2 = e + d a0 (associativity). An equation l = r if C is decreasing when
[l] > [r] and [l] > [u] for every term u of C that is evaluated (as RPO: both
sides of u = v, the v of u := v), for all values >= b of its variables:
with every variable X written b + y_X, every coefficient of [l] - [u] in the
y's is >= 0 and its constant part > 0. For linear interpretations this is
exact; for nonlinear ones it is sufficient (absolute positiveness). With
conditional equations, the order must also be a simplification order (MTA):
[f(x1,...,xn)] > xi, added as equations f(x1,...,xn) = xi.

The coefficients are unknowns, so the conditions are polynomial constraints
over them (non-linear: compositions multiply coefficients), solved by z3
through Maude-SE's smtCheck(F, 'QF_NIA, true), which returns a model. The
model is then checked exactly, with numbers (check_model): the equations
reported as proved are those the numeric interpretation proves.

Modes:
  poly      every equation decreasing if possible; otherwise the most of them
            (binary search on their number). The module terminates if all are.
  poly-rpo  rule removal: an interpretation under which every equation weakly
            decreases ([l] >= [r]) and some strictly; those are removed, and
            again, until none is left or none can be removed; the rest go to
            RPO (rpoSearch on the module without the removed equations,
            judged by RPO's NuITP check). The module terminates if RPO proves
            all of them: the removed equations can only be applied finitely
            often in any reduction, and the rest terminate. For conditional
            equations, each is taken with its conditions (l > u, l >= u) as
            above; the subterm property needed for them is RPO's (and every
            [f] is weakly monotone, so f(..x..) >= x for all of them).

As RPO[M] does, a module with memberships is first given MB2OS, and then
one with identities (id:, left-id:, right-id:) ID-REMOVE: the interpretation
is searched for, and judged, on the identity equations (f(e, X) = X) and the
variants of the equations, which Maude rewrites with; it proves the
termination of the module modulo its identities ('steps' in the result).
Interpreting the identities directly ([f](e, x) = x, which forces [e] = 0
and no constant part in [f]) is sound but proves almost nothing; and the RPO
of POLY+RPO (rpoSearch) does not handle identities. The resulting module
must be in RPO's fragment (rpoSupported).

Documented in the MTT 2.0 report, repository mtt-docs (Sections "Polynomial
interpretations" to "Implementation of POLY", and the comparison on the TPDB).
"""
import os, re, subprocess, sys, time, json, pathlib, itertools

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mttenv                                       # MAUDE: env, mtt.env, PATH
from mttload import loadable                        # the user's file, without its quit
EXP_MAUDE = mttenv.maude()
SENTINEL = "'POLY-SENTINEL"


# ---------------------------------------------------------------------------
# The experimental Maude (module, RPO), as an interactive session
# ---------------------------------------------------------------------------

class ExpMaude:
    def __init__(self):
        env = dict(os.environ)
        env.pop('MAUDE_LIB', None)
        self.p = subprocess.Popen([EXP_MAUDE, '-no-banner', '-no-advise', '-no-tecla'],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1, env=env,
                                  cwd=str(HERE))
        self.module = 'POLY-META'

    def run(self, text):
        self.p.stdin.write(text + '\nred in QID : %s .\n' % SENTINEL)
        self.p.stdin.flush()
        out = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('experimental Maude ended:\n' + ''.join(out)[-2000:])
            if line.startswith('result Qid: ' + SENTINEL):
                break
            out.append(line)
        text = ''.join(out)
        i = text.rfind('==========================================\nreduce in QID')
        return text[:i] if i >= 0 else text

    def red(self, term):
        out = self.run('red in %s : %s .' % (self.module, term))
        m = re.search(r'^result [^:\n]*:\s*(.*)', out, re.M | re.S)
        if not m:
            raise RuntimeError('no result for red %s:\n%s' % (term[:200], out[-2000:]))
        return re.sub(r'\n\s*', ' ', m.group(1)).strip()

    def string(self, term):
        r = self.red(term)
        if not r.startswith('"'):
            raise RuntimeError('not a string: ' + r[:500])
        return r[1:-1]

    def close(self):
        try:
            self.p.stdin.write('quit\n')
            self.p.stdin.flush()
            self.p.wait(5)
        except Exception:
            self.p.kill()


# ---------------------------------------------------------------------------
# Maude-SE (z3)
# ---------------------------------------------------------------------------

class Solver:
    """Maude-SE's smtCheck with z3, yices (with MCSAT: the Python package must
    load a libyices built with MCSAT) or cvc5;
    timeout per call, in seconds (an unknown answer when reached)."""
    def __init__(self, timeout, name='z3'):
        os.environ.pop('MAUDE_LIB', None)
        from maudeSE import maude as m
        from maudeSE.factory import Factory
        ms = int(timeout * 1000)
        if name == 'z3':
            import z3
            z3.set_param('timeout', ms)
            from maudeSE.converter.z3 import Z3Converter as Conv
            from maudeSE.connector.z3 import Z3Connector as Conn
        elif name == 'yices':
            import yices
            from yices import Yices
            if not Yices.has_mcsat():
                raise RuntimeError('this yices has no MCSAT: QF_NIA would be answered unknown')
            from maudeSE.converter.yices import YicesConverter as Conv
            from maudeSE.connector.yices import YicesConnector as Conn
            check = yices.Context.check_context
            yices.Context.check_context = lambda self, params=None, timeout=timeout: check(self, params, timeout)
        elif name == 'cvc5':
            from maudeSE.converter.cvc5 import Cvc5Converter as Conv
            from maudeSE.connector.cvc5 import Cvc5Connector as Conn
            init = Conv.__init__
            def conv_init(self):
                init(self)
                self.solver.setOption('tlimit-per', str(ms))
            Conv.__init__ = conv_init
        else:
            raise ValueError('unknown solver ' + name)
        m.setSmtSolver(name)
        f = Factory()
        f.register(name, Conv, Conn)
        f.install(name)
        m.init(advise=False)
        m.load('smt.maude')
        m.load('smt-check.maude')
        self.mod = m.getModule('SMT-CHECK')
        self.calls, self.seconds = 0, 0.0

    def check(self, formula):
        """A model {name: value}, False (unsat) or None (unknown)."""
        t0 = time.time()
        t = self.mod.parseTerm("smtCheck(%s, 'QF_NIA, true)" % formula)
        if t is None:
            raise RuntimeError('Maude-SE cannot parse the formula ' + formula[:500])
        t.reduce()
        self.calls += 1
        self.seconds += time.time() - t0
        s = str(t)
        if s == '(false).Bool' or s == 'false':
            return False
        if not s.startswith('{'):
            return None
        model = {}
        for name, val in re.findall(r'(\w+):(?:Integer|Boolean) \|-> \(?(-?\d+|true|false)\)?', s):
            model[name] = int(val) if val not in ('true', 'false') else val == 'true'
        return model


# ---------------------------------------------------------------------------
# Terms and equations, from POLY-META's strings
# ---------------------------------------------------------------------------

def sexprs(text):
    """The top-level s-expressions of text, as (tree, source) pairs: tree a list
    of tokens and lists, source its text (tokens joined by single spaces).
    Tokens are separated by spaces; '(', '(eq' and '(op' open, ')' closes."""
    out, stack, cur, span = [], [], None, []
    for tok in text.split():
        span.append(tok)
        if tok in ('(', '(eq', '(op'):
            if cur is not None:
                stack.append(cur)
            cur = [] if tok == '(' else [tok[1:]]
        elif tok == ')':
            done, cur = cur, (stack.pop() if stack else None)
            if cur is None:
                out.append((done, ' '.join(span)))
                span = []
            else:
                cur.append(done)
        else:
            cur.append(tok)
    return out


def term(tree):
    """(None, name) or (f, (args...))."""
    if isinstance(tree, str):
        assert tree.startswith('?'), tree
        return (None, tree[1:])
    return (tree[0], tuple(term(a) for a in tree[1:]))


def show(t):
    if t[0] is None:
        return t[1]
    return t[0] if not t[1] else '%s(%s)' % (t[0], ', '.join(show(a) for a in t[1]))


def variables(t, acc=None):
    acc = set() if acc is None else acc
    if t[0] is None:
        acc.add(t[1])
    else:
        for a in t[1]:
            variables(a, acc)
    return acc


# ---------------------------------------------------------------------------
# Polynomials: {(ymono, umono): int}, monos sorted tuples of names (with
# repetition for powers); y's are the variables of terms (X = b + y_X),
# u's the unknown coefficients.
# ---------------------------------------------------------------------------

def padd(p, q, k=1):
    r = dict(p)
    for m, c in q.items():
        r[m] = r.get(m, 0) + k * c
        if r[m] == 0:
            del r[m]
    return r


def pmul(p, q):
    r = {}
    for (y1, u1), c1 in p.items():
        for (y2, u2), c2 in q.items():
            m = (tuple(sorted(y1 + y2)), tuple(sorted(u1 + u2)))
            r[m] = r.get(m, 0) + c1 * c2
            if r[m] == 0:
                del r[m]
    return r


def const(n):
    return {((), ()): n} if n else {}


def unk(name):
    return {((), (name,)): 1}


def yvar(name):
    return {((name,), ()): 1}


def coefficients(p):
    """{ymono: {umono: int}}"""
    out = {}
    for (y, u), c in p.items():
        out.setdefault(y, {})[u] = c
    return out


def evaluate(cpoly, model):
    s = 0
    for u, c in cpoly.items():
        v = c
        for name in u:
            v *= model[name]
        s += v
    return s


# ---------------------------------------------------------------------------
# The interpretation template
# ---------------------------------------------------------------------------

class Template:
    def __init__(self, ops, shape, fixed_min, maxc):
        self.shape, self.maxc = shape, maxc
        self.n = 0
        self.side = []           # constraints on the unknowns: (poly, '>=' or '===')
        self.unknowns = []       # (name, lower bound)
        self.b = const(fixed_min) if fixed_min is not None else self.new('B', 2, upper=False)
        self.interp = {}         # (name, arity) -> (kind, params)
        for (name, arity), flags in sorted(ops.items()):
            self.interp[(name, arity)] = self.make(name, arity, flags)

    def new(self, hint, low, upper=True):
        self.n += 1
        name = 'U%d' % self.n
        self.unknowns.append((name, low, hint, upper))
        return unk(name)

    def make(self, name, arity, flags):
        nonlin = self.shape == 'nonlinear' and arity == 2
        if arity == 0:
            c = self.new('%s' % name, None)
            self.side.append((padd(c, self.b, -1), '>='))     # [c] >= b
            return ('const', c)
        if 'a' in flags and arity == 2:
            a0 = self.new('%s.0' % name, 0)
            if nonlin:
                d = self.new('%s.d' % name, 0)
                e = self.new('%s.e' % name, 1)
                # e^2 = e + d a0
                self.side.append((padd(pmul(e, e), padd(e, pmul(d, a0)), -1), '==='))
                return ('lin', [e, e], a0, d)
            return ('lin', [const(1), const(1)], a0, None)
        coeffs = []
        if 'c' in flags and arity == 2:
            a = self.new('%s.1' % name, 1)
            coeffs = [a, a]
        else:
            coeffs = [self.new('%s.%d' % (name, i + 1), 1) for i in range(arity)]
        a0 = self.new('%s.0' % name, 0)
        d = self.new('%s.d' % name, 0) if nonlin else None
        return ('lin', coeffs, a0, d)

    def apply(self, key, args):
        kind, *ps = self.interp[key]
        if kind == 'const':
            return ps[0]
        coeffs, a0, d = ps
        r = dict(a0)
        for a, x in zip(coeffs, args):
            r = padd(r, pmul(a, x))
        if d is not None:
            r = padd(r, pmul(d, pmul(args[0], args[1])))
        return r

    def bounds(self):
        out = []
        for name, low, _, upper in self.unknowns:
            if low is not None:
                out.append('%s:Integer >= %d' % (name, low))
            if self.maxc is not None and upper:
                out.append('%s:Integer <= %d' % (name, self.maxc))
        return out + [rel(coefficients(p).get((), {}), op) for p, op in self.side]


class Interp:
    """Terms to polynomials, for a template and the operators' arities."""
    def __init__(self, tpl, ops):
        self.tpl, self.ops = tpl, ops

    def key(self, f, n):
        if (f, n) in self.ops:
            return (f, n)
        if n > 2 and 'a' in self.ops.get((f, 2), ''):
            return (f, 2)
        raise KeyError('no operator %s with %d arguments' % (f, n))

    def of(self, t):
        if t[0] is None:
            return padd(self.tpl.b, yvar(t[1]))
        args = [self.of(a) for a in t[1]]
        k = self.key(t[0], len(args))
        if k[1] == 2 and len(args) > 2:          # a flattened assoc term
            r = self.tpl.apply(k, args[:2])
            for a in args[2:]:
                r = self.tpl.apply(k, [r, a])
            return r
        return self.tpl.apply(k, args)


# ---------------------------------------------------------------------------
# Constraints as Maude-SE strings
# ---------------------------------------------------------------------------

def umono_str(u):
    return ' * '.join('%s:Integer' % n for n in u)


def lin_str(cpoly, sign):
    """The sum of the terms of cpoly with coefficients of the given sign, positive."""
    parts = []
    for u, c in sorted(cpoly.items()):
        if (c > 0) != (sign > 0):
            continue
        c = abs(c)
        if not u:
            parts.append('%d' % c)
        elif c == 1:
            parts.append('(%s)' % umono_str(u))
        else:
            parts.append('(%d * %s)' % (c, umono_str(u)))
    return balanced(parts, '+', '0')


def rel(cpoly, op):
    return '(%s %s %s)' % (lin_str(cpoly, 1), op, lin_str(cpoly, -1))


def balanced(parts, op, unit):
    """parts joined by the binary op as a balanced tree: Maude's _and_, _or_
    and _+_ on Boolean and Integer are not associative, and a long chain
    nests as deep as it is long (Maude-SE's converter is recursive)."""
    parts = list(parts)
    if not parts:
        return unit
    while len(parts) > 1:
        parts = ['(%s %s %s)' % (parts[i], op, parts[i + 1]) if i + 1 < len(parts) else parts[i]
                 for i in range(0, len(parts), 2)]
    return parts[0]


def conj(parts):
    return balanced([p for p in parts if p != 'true'], 'and', 'true')


def disj(parts):
    return balanced(parts, 'or', 'false')


def compare(p, strict):
    """[l] - [u] = p > 0 (strict) or >= 0 for all y >= 0: the coefficients of
    the y-monomials >= 0 and the constant part > 0 (>= 0)."""
    cs = coefficients(p)
    parts = [rel(c, '>=') for y, c in cs.items() if y != ()]
    c0 = cs.get((), {})
    parts.append(rel(c0, '>' if strict else '>='))
    return conj(parts)


def numeric_ok(p, model, strict):
    cs = coefficients(p)
    for y, c in cs.items():
        v = evaluate(c, model)
        if y == ():
            if v < 0 or (strict and v == 0):
                return False
        elif v < 0:
            return False
    if strict and () not in cs:
        return False
    return True


# ---------------------------------------------------------------------------
# The problem
# ---------------------------------------------------------------------------

class Problem:
    def __init__(self, ops, eqs, shape, fixed_min, maxc, simplification, idents=None):
        self.tpl = Template(ops, shape, fixed_min, maxc)
        self.it = Interp(self.tpl, ops)
        # identities: [f](e, x) = x and/or [f](x, e) = x, as polynomials in x
        self.ideqs = []
        for (f, n), sides in (idents or {}).items():
            x = (None, '_id')
            for side, e in sides:
                if side in ('i', 'l'):
                    self.ideqs.append(padd(self.it.of((f, (e, x))), self.it.of(x), -1))
                if side in ('i', 'r'):
                    self.ideqs.append(padd(self.it.of((f, (x, e))), self.it.of(x), -1))
        self.eqs = eqs               # [(source, l, r, conds)]
        # per equation: the differences [l] - [u], u in r and the condition terms
        self.diffs = []
        for src, l, r, conds in eqs:
            pl = self.it.of(l)
            self.diffs.append([padd(pl, self.it.of(u), -1) for u in (r,) + tuple(conds)])
        # simplification: f(x1..xn) > xi
        self.simp = []
        if simplification:
            for (f, n), flags in ops.items():
                if n == 0:
                    continue
                xs = [(None, '_s%d' % i) for i in range(n)]
                pf = self.it.of((f, tuple(xs)))
                for x in xs:
                    self.simp.append(padd(pf, self.it.of(x), -1))

    def base(self):
        return conj(self.tpl.bounds() + [compare(p, True) for p in self.simp] +
                    [rel(c, '===') for p in self.ideqs for c in coefficients(p).values()])

    def strict(self, i):
        return conj(compare(p, True) for p in self.diffs[i])

    def weak(self, i):
        return conj(compare(p, False) for p in self.diffs[i])

    def proved(self, model, idx=None):
        """The equations the numeric interpretation proves (strictly)."""
        idx = range(len(self.eqs)) if idx is None else idx
        return [i for i in idx if all(numeric_ok(p, model, True) for p in self.diffs[i])]

    def weakly(self, model, idx):
        return all(numeric_ok(p, model, False) for i in idx for p in self.diffs[i])

    def model_ok(self, model):
        """The interpretation itself, with numbers: the bounds of the
        coefficients, the axioms (constants >= b, associativity) and, with
        conditional equations, the simplification property."""
        for name, low, _, _ in self.tpl.unknowns:
            if low is not None and model[name] < low:
                return False
        for p, op in self.tpl.side:
            v = evaluate(coefficients(p).get((), {}), model)
            if (op == '>=' and v < 0) or (op == '===' and v != 0):
                return False
        for p in self.ideqs:
            if any(evaluate(c, model) != 0 for c in coefficients(p).values()):
                return False
        return all(numeric_ok(p, model, True) for p in self.simp)

    def numeric(self, model):
        """The interpretation with numbers: b, and per operator ('const', v)
        or (coefficients, a0, d)."""
        ev = lambda p: evaluate(coefficients(p).get((), {}), model)
        out = {}
        for k, (kind, *ps) in self.tpl.interp.items():
            if kind == 'const':
                out[k] = ('const', ev(ps[0]))
            else:
                coeffs, a0, d = ps
                out[k] = ([ev(a) for a in coeffs], ev(a0), ev(d) if d is not None else 0)
        return ev(self.tpl.b), out

    def describe(self, model):
        out = {}
        b = evaluate(coefficients(self.tpl.b).get((), {}), model)
        assert self.model_ok(model), 'the model is not a valid interpretation'
        for (f, n), (kind, *ps) in sorted(self.tpl.interp.items()):
            if kind == 'const':
                v = evaluate(coefficients(ps[0]).get((), {}), model)
                out['%s/%d' % (f, n)] = {'poly': str(v), 'metadata': str(v)}
                continue
            coeffs, a0, d = ps
            cs = [evaluate(coefficients(a).get((), {}), model) for a in coeffs]
            c0 = evaluate(coefficients(a0).get((), {}), model)
            dv = evaluate(coefficients(d).get((), {}), model) if d is not None else 0
            xs = ['x%d' % (i + 1) for i in range(n)]
            terms = ['%s%s' % ('' if c == 1 else '%d*' % c, x) for c, x in zip(cs, xs)]
            if dv:
                terms.append('%s%s' % ('' if dv == 1 else '%d*' % dv, '*'.join(xs)))
            if c0:
                terms.append(str(c0))
            out['%s/%d' % (f, n)] = {'poly': ' + '.join(terms),
                                     'metadata': None if dv else ' '.join(map(str, cs + [c0]))}
        return b, out



# ---------------------------------------------------------------------------
# The checker: an interpretation with numbers, checked on its own (it shares
# nothing with the encoding but the parsed terms)
# ---------------------------------------------------------------------------

def _nadd(p, q, k=1):
    r = dict(p)
    for m, c in q.items():
        r[m] = r.get(m, 0) + k * c
    return {m: c for m, c in r.items() if c}


def _nmul(p, q):
    r = {}
    for m1, c1 in p.items():
        for m2, c2 in q.items():
            m = tuple(sorted(m1 + m2))
            r[m] = r.get(m, 0) + c1 * c2
    return {m: c for m, c in r.items() if c}


class Checker:
    """Values of terms as polynomials in y_X >= 0, X = b + y_X, with integer
    coefficients; l > u when every coefficient of [l] - [u] is >= 0 and its
    constant part > 0."""
    def __init__(self, b, num, ops, idents):
        self.b, self.num, self.ops, self.idents = b, num, ops, idents

    def val(self, t):
        if t[0] is None:
            return _nadd({(): self.b} if self.b else {}, {(t[1],): 1})
        f, args = t[0], [self.val(a) for a in t[1]]
        if (f, len(args)) in self.num:
            return self.app((f, len(args)), args)
        assert len(args) > 2 and 'a' in self.ops[(f, 2)], (f, len(args))
        r = self.app((f, 2), args[:2])
        for a in args[2:]:
            r = self.app((f, 2), [r, a])
        return r

    def app(self, k, args):
        it = self.num[k]
        if it[0] == 'const':
            return {(): it[1]} if it[1] else {}
        cs, a0, d = it
        r = {(): a0} if a0 else {}
        for c, a in zip(cs, args):
            r = _nadd(r, a, c)
        if d:
            r = _nadd(r, _nmul(args[0], args[1]), d)
        return r

    def greater(self, l, u, strict=True):
        diff = _nadd(self.val(l), self.val(u), -1)
        if any(c < 0 for c in diff.values()):
            return False
        return diff.get((), 0) > 0 if strict else True

    def valid(self, simplification):
        """The interpretation itself: monotone, constants >= b >= 0, the
        axioms (comm, assoc, identities) and, if asked, the subterm property."""
        for (f, n), it in self.num.items():
            if it[0] == 'const':
                if it[1] < self.b:
                    return 'constant %s below b' % f
                continue
            cs, a0, d = it
            if min(cs) < 1 or a0 < 0 or d < 0:
                return 'not monotone: %s' % f
            fl = self.ops[(f, n)]
            if 'c' in fl and cs[0] != cs[1]:
                return 'not commutative: %s' % f
            if 'a' in fl:
                x, y, z = (None, '_x'), (None, '_y'), (None, '_z')
                l = self.val((f, ((f, (x, y)), z)))
                r = self.val((f, (x, (f, (y, z)))))
                if _nadd(l, r, -1):
                    return 'not associative: %s' % f
            for side, e in self.idents.get((f, n), []):
                x = (None, '_x')
                for t in ([(f, (e, x))] if side in 'il' else []) + ([(f, (x, e))] if side in 'ir' else []):
                    if _nadd(self.val(t), self.val(x), -1):
                        return 'identity not respected: %s' % f
            if simplification:
                xs = tuple((None, '_s%d' % i) for i in range(n))
                if not all(self.greater((f, xs), x) for x in xs):
                    return 'no subterm property: %s' % f
        return None

    def proved(self, eqs, idx, strict=True):
        return [i for i in idx
                if all(self.greater(eqs[i][1], u, strict) for u in (eqs[i][2],) + tuple(eqs[i][3]))]

# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def count_term(ss):
    return balanced(['(%s:Boolean ? 1 : 0)' % s for s in ss], '+', '0')


def best_poly(pb, solver, log, most=True):
    """Every equation strictly if possible, else the most of them (binary
    search, if most). Returns the model, the equations it proves, and the
    search's figures: first (proved by the first model, the one the cheap
    answer would give), best (the most found), bound (an upper bound on the
    most possible, from the counts the solver refuted: unsat, not unknown)."""
    n = len(pb.eqs)
    base = pb.base()
    allf = conj([base] + [pb.strict(i) for i in range(n)])
    m = solver.check(allf)
    log.append(('all', m is not False and m is not None))
    if m:
        pr = pb.proved(m)
        return m, pr, {'first': len(pr), 'best': len(pr), 'bound': n}
    bound = n - 1 if m is False else n
    # the most: S_i implies strict_i, sum S_i >= k (binary search)
    ss = ['S%d' % i for i in range(n)]
    impl = conj('(%s:Boolean implies %s)' % (s, pb.strict(i)) for i, s in enumerate(ss))
    m0 = solver.check(conj([base, impl]))
    if not m0:
        log.append(('base', 'unsat' if m0 is False else 'unknown'))
        return None, [], {'first': 0, 'best': 0, 'bound': 0 if m0 is False else n}
    best = pb.proved(m0)
    bestm, first = m0, len(best)
    lo, hi = len(best) + 1, n - 1
    while most and lo <= hi:
        k = (lo + hi) // 2
        m = solver.check(conj([base, impl, '((%s) >= %d)' % (count_term(ss), k)]))
        log.append(('most>=%d' % k, 'sat' if m else ('unsat' if m is False else 'unknown')))
        if m:
            pr = pb.proved(m)
            if len(pr) > len(best):
                best, bestm = pr, m
            lo = max(k, len(pr)) + 1
        else:
            hi = k - 1
            if m is False:
                bound = min(bound, k - 1)
    return bestm, best, {'first': first, 'best': len(best), 'bound': bound}


def removal(pb, solver, log):
    """Rule removal: rounds of (all weakly, some strictly); the removed indices
    per round with the model."""
    left = list(range(len(pb.eqs)))
    rounds = []
    base = pb.base()
    while left:
        ss = ['S%d' % i for i in left]
        f = conj([base] + [pb.weak(i) for i in left] +
                 ['(%s:Boolean implies %s)' % (s, pb.strict(i)) for s, i in zip(ss, left)] +
                 [disj('%s:Boolean' % s for s in ss)])
        m = solver.check(f)
        log.append(('remove', len(left), m is not False and m is not None))
        if not m:
            break
        assert pb.weakly(m, left), 'the model does not weakly orient the equations'
        gone = pb.proved(m, left)
        assert gone, 'the model removes nothing'
        rounds.append((gone, m))
        left = [i for i in left if i not in gone]
    return rounds, left


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def mstr(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('"', '\\"')


def poly(file, module, mode='poly', shape='linear', fixed_min=None, maxc=None, timeout=20,
         exp=None, solver=None, solver_name='z3'):
    t0 = time.time()
    own = exp is None
    exp = exp or ExpMaude()
    try:
        exp.run('load %s\nload %s' % (HERE / 'poly.maude', loadable(file)))
        res = {'module': module, 'mode': mode, 'shape': shape}
        # as RPO[M]: memberships replaced by predicates (MB2OS), then
        # identities removed (ID-REMOVE), so that the interpretation is
        # searched for, and judged, on the identity equations and the
        # variants of the equations, which Maude rewrites with
        cur, res['steps'] = module, []
        if exp.red("mbHas(upModule('%s, true))" % cur) in ('true', '(true).Bool'):
            out = exp.run('make POLY-INPUT-MB2OS is MB2OS[%s] endm' % cur)
            if 'Warning' in out:
                res['unsupported'] = 'MB2OS: ' + out.strip()[-500:]
                return res
            cur = 'POLY-INPUT-MB2OS'
            res['steps'].append('MB2OS')
        if has_identities(exp.string("polyOps(upModule('%s, true))" % cur)):
            out = exp.run('make POLY-INPUT-ID-REMOVE is ID-REMOVE[%s] endm' % cur)
            if 'Warning' in out:
                res['unsupported'] = 'ID-REMOVE: ' + out.strip()[-500:]
                return res
            cur = 'POLY-INPUT-ID-REMOVE'
            res['steps'].append('ID-REMOVE')
        M = "upModule('%s, true)" % cur
        if exp.red('rpoSupported(%s)' % M) not in ('true', '(true).Bool'):
            res['unsupported'] = exp.red('rpoUnsupportedMsg(%s)' % M)[:500]
            return res
        ops, idents = {}, {}       # idents: (f, n) -> [(side, identity term)]
        for tree, _ in sexprs(exp.string('polyOps(%s)' % M)):
            _, name, arity, *flags = tree
            k = (name, int(arity))
            letters = ''
            for j, fl in enumerate(flags):
                if isinstance(fl, list):
                    idents.setdefault(k, []).append((flags[j - 1], term(fl)))
                elif fl not in ('i', 'l', 'r'):
                    letters += fl
            ops[k] = ''.join(sorted(set(ops.get(k, '') + letters)))
        if idents:
            fixed_min = 0       # the identity elements are 0
        eqs = []
        for tree, src in sexprs(exp.string('polyEqs(%s)' % M)):
            ts = [term(x) for x in tree[1:]]
            eqs.append((src, ts[0], ts[1], tuple(ts[2:])))
        res['eqs'] = len(eqs)
        conditional = any(e[3] for e in eqs)
        solver = solver or Solver(timeout, solver_name)
        res['solver'] = solver_name
        pb = Problem(ops, eqs, shape, fixed_min, maxc, simplification=conditional and mode == 'poly',
                     idents=idents)
        log = []
        simp = conditional and mode == 'poly'

        def checked(m, idx, strict=True):
            """The equations of idx the checker proves with the model m (and
            records any disagreement with the encoding)."""
            ck = Checker(*pb.numeric(m), ops, idents)
            bad = ck.valid(simp)
            if bad:
                res.setdefault('checker', []).append(bad)
                return []
            got = ck.proved(eqs, idx, strict)
            want = pb.proved(m, idx) if strict else (list(idx) if pb.weakly(m, idx) else [])
            if got != want:
                res.setdefault('checker', []).append('disagrees: encoding %s, checker %s' % (want, got))
            return got

        if mode == 'poly':
            m, proved, res['most'] = best_poly(pb, solver, log)
            proved = checked(m, range(len(eqs))) if m else []
            res['proved'] = len(proved)
            res['unproved'] = len(eqs) - len(proved)
            res['unproved_eqs'] = [eq_text(eqs[i]) for i in range(len(eqs)) if i not in proved]
            if m:
                res['min'], res['interpretation'] = pb.describe(m)
        else:
            rounds, left = removal(pb, solver, log)
            # the checker: each round, every equation left weakly, those removed strictly
            done = list(range(len(eqs)))
            for j, (gone, m) in enumerate(rounds):
                if checked(m, done, False) != done or checked(m, gone) != gone:
                    rounds = rounds[:j]
                    break
                done = [i for i in done if i not in gone]
            left = done
            res['removed'] = [[eq_text(eqs[i]) for i in gone] for gone, _ in rounds]
            res['interpretations'] = [pb.describe(m)[1] for _, m in rounds]
            res['left'] = len(left)
            res['unproved'] = 0
            if left:
                drop = ' ;; '.join(mstr(eqs[i][0]) for i in range(len(eqs)) if i not in left) or 'noShow'
                rest = 'polyRest(%s, %s)' % (M, drop)
                exp.run('fmod POLY-REST is pr POLY-META . op R : -> Module [memo] . '
                        'eq R = rpoSearch(%s) . endfm' % rest)
                exp.module = 'POLY-REST'
                un = int(exp.red('rpoNEqs(rpoFailsBy(rpoNuitp, R))'))
                co = int(exp.red('rpoNEqs(rpoContraBy(rpoNuitp, R, rpoFailsBy(rpoNuitp, R)))'))
                exp.module = 'POLY-META'
                res['rpo_unproved'], res['rpo_contradicted'] = un, co
                res['unproved'] = un
        res['calls'] = solver.calls
        res['solver_seconds'] = round(solver.seconds, 2)
        res['seconds'] = round(time.time() - t0, 2)
        res['log'] = log
        return res
    finally:
        if own:
            exp.close()


def has_identities(ops):
    """Whether some operator of polyOps' string has an identity (a flag
    that is a list: the identity term)."""
    return any(isinstance(fl, list) for tree, _ in sexprs(ops) for fl in tree[3:])


def deep(f, *a, **kw):
    """Run f in a thread with a large stack (Maude-SE's converter to z3 is
    recursive)."""
    import threading
    sys.setrecursionlimit(1000000)
    threading.stack_size(1 << 29)
    box = {}
    def body():
        try:
            box['r'] = f(*a, **kw)
        except BaseException as e:
            box['e'] = e
    t = threading.Thread(target=body)
    t.start(); t.join()
    if 'e' in box:
        raise box['e']
    return box['r']


def eq_text(e):
    src, l, r, conds = e
    s = '%s = %s' % (show(l), show(r))
    if conds:
        s += ' if ' + ', '.join(show(c) for c in conds)
    return s


def main():
    import argparse
    ap = argparse.ArgumentParser(description='POLY and POLY+RPO')
    ap.add_argument('file')
    ap.add_argument('module')
    ap.add_argument('--mode', default='poly', choices=['poly', 'poly-rpo'])
    ap.add_argument('--shape', default='linear', choices=['linear', 'nonlinear'])
    ap.add_argument('--min', default='auto')
    ap.add_argument('--max', type=int, default=None)
    ap.add_argument('--timeout', type=float, default=20)
    ap.add_argument('--solver', default='z3', choices=['z3', 'yices', 'cvc5'])
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    fixed = None if a.min == 'auto' else int(a.min)
    res = deep(poly, str(pathlib.Path(a.file).resolve()), a.module, a.mode, a.shape, fixed, a.max, a.timeout,
               solver_name=a.solver)
    if a.json:
        print(json.dumps(res))
        return
    for k, v in res.items():
        if k in ('interpretation',):
            print('interpretation (variables >= %s):' % res.get('min'))
            for f, d in v.items():
                print('  [%s] = %s%s' % (f, d['poly'], '' if d['metadata'] is None
                                         else '    metadata "%s"' % d['metadata']))
        elif k == 'interpretations':
            for j, it in enumerate(v):
                print('round %d interpretation:' % (j + 1))
                for f, d in it.items():
                    print('  [%s] = %s' % (f, d['poly']))
        else:
            print('%s: %s' % (k, v))


if __name__ == '__main__':
    main()
