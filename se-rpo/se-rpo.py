#!/usr/bin/env python3
"""SE-RPO: the problem of RPO (../rpo.maude) solved by Maude-SE, which gives models.

Usage (from anywhere; MAUDE_LIB is unset for both Maudes):
    se-rpo/.venv/bin/python se-rpo/se-rpo.py FILE MODULE [--solver z3|yices] [--order pref|model] [--rounds N] [--out RESULT.maude] [--json]

FILE is loaded in the experimental Maude (it defines MODULE); SE-RPO searches
an RPO for the equations of MODULE, as RPO[MODULE] does (after MB2OS,
ID-REMOVE and UNRAVEL, when the module needs them), and prints:
    eqs N / unproved N / contradicted N   (judged by RPO's NuITP check)
    the advisories (or warnings) RPO gives with that order,
    the solver calls, and the order (the rpo and lex attributes).
With --json, it prints only the result as JSON (as the probe reads it). With
--out, it writes a Maude file that rebuilds the result in the
experimental Maude without the solver (the model is in it): the flattened
module with the attributes (SE-RESULT, op seResult) and the structured one
(op seStructuredResult), as RPO[MODULE] gives them.

Two Maudes: the experimental one (module transformers, rpo.maude,
se-rpo.maude), kept open as one interactive session through
pipes, builds the formula, reads the order off a model and judges it; the
Maude of Maude-SE (Python bindings, its own standard Maude) solves, with z3
(the default) or Yices2 (--solver yices): smtCheck(F, 'QF_LIA, true) returns a
model or false. The converters and connectors are se_converter.py (z3) and
se_yices.py (Yices), the same changes to Maude-SE's own. See README.md.
"""
import os, re, subprocess, sys, time, pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mttenv                                       # MAUDE: env, mtt.env, PATH
from mttload import loadable                        # the user's file, without its quit
EXP_MAUDE = mttenv.maude()
SENTINEL = "'SE-RPO-SENTINEL"
SMT_ROUNDS = 10


# ---------------------------------------------------------------------------
# The experimental Maude, as an interactive session
# ---------------------------------------------------------------------------

class ExpMaude:
    def __init__(self):
        env = dict(os.environ)
        env.pop('MAUDE_LIB', None)
        self.p = subprocess.Popen([EXP_MAUDE, '-no-banner', '-no-advise', '-no-tecla'],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
        self.module = 'SE-RPO-CORE'

    def run(self, text):
        """Send commands; return everything Maude prints until the sentinel."""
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
        """The result of reducing term in the current module, on one line."""
        out = self.run('red in %s : %s .' % (self.module, term))
        m = re.search(r'^result [^:\n]*: (.*)', out, re.M | re.S)
        if not m:
            raise RuntimeError('no result for red %s:\n%s' % (term[:200], out[-2000:]))
        return re.sub(r'\n\s*', ' ', m.group(1)).strip()

    def close(self):
        try:
            self.p.stdin.write('quit\n')
            self.p.stdin.flush()
            self.p.wait(5)
        except Exception:
            self.p.kill()


# ---------------------------------------------------------------------------
# Maude-SE
# ---------------------------------------------------------------------------

class MaudeSE:
    """smtCheck of Maude-SE (z3 or Yices2, through Python connectors), on formulas
    given as metaterms of Maude's INTEGER module."""

    def __init__(self, solver='z3'):
        os.environ.pop('MAUDE_LIB', None)
        from maudeSE import maude as m
        from maudeSE.factory import Factory
        sys.path.insert(0, str(HERE))
        if solver == 'z3':
            import se_converter as conv
            classes = (conv.SeZ3Converter, conv.SeZ3Connector)
        elif solver == 'yices':
            import se_yices as conv
            classes = (conv.SeYicesConverter, conv.SeYicesConnector)
        else:
            raise ValueError('solver: z3 or yices')
        self.solver, self.clear_cache = solver, conv.clear_cache
        m.setSmtSolver(solver)
        f = Factory()
        f.register(solver, *classes)
        f.install(solver)
        m.init(advise=False)
        m.load('smt.maude')
        m.load('smt-check.maude')
        self.meta = m.getModule('META-LEVEL')
        self.mod = m.getModule('SMT-CHECK')
        tpl = self.mod.parseTerm("smtCheck(B:Boolean, 'QF_LIA, true)")
        self.check_sym = tpl.symbol()
        self.check_args = list(tpl.arguments())[1:]
        self.and_sym = self.mod.parseTerm('B1:Boolean and B2:Boolean').symbol()
        self.eq_sym = self.mod.parseTerm('B1:Boolean === B2:Boolean').symbol()
        self.names = 0
        self.calls = 0
        self.seconds = 0.0

    def down(self, metaterm):
        t = self.mod.downTerm(self.meta.parseTerm(metaterm))
        if t is None:
            raise RuntimeError('Maude-SE cannot read the formula ' + metaterm[:300])
        return t

    def downs(self, metatermlist):
        """A TermList metaterm, '(t1, t2, ...)' or 'empty', as terms."""
        if metatermlist == 'empty':
            return []
        t = self.meta.parseTerm(metatermlist)
        t.reduce()
        args = list(t.arguments()) if str(t.symbol()) in ('_,_', '_`,_') else [t]
        ts = [self.mod.downTerm(a) for a in args]
        if None in ts:
            bad = [str(a) for a, t in zip(args, ts) if t is None]
            raise RuntimeError('Maude-SE cannot read the constraints ' + bad[0][:1500])
        return ts

    def parse(self, text):
        return self.mod.parseTerm(text)

    def named(self, t):
        """t as the two constraints Xk === t and Xk, Xk a fresh Boolean
        variable: the converter caches definitions, so t is converted once
        however many calls it is part of (the decisions of read_pref)."""
        self.names += 1
        v = self.parse('X%d:Boolean' % self.names)
        return [self.eq_sym.makeTerm([v, t]), v.copy()]

    def conj(self, terms):
        acc = terms[0].copy()
        for t in terms[1:]:
            acc = self.and_sym.makeTerm([acc, t.copy()])
        return acc

    def check(self, terms):
        """A model ({name: value}, values int or bool) of the conjunction, or None."""
        q = self.check_sym.makeTerm([self.conj(terms)] + [a.copy() for a in self.check_args])
        t0 = time.time()
        q.reduce()
        self.seconds += time.time() - t0
        self.calls += 1
        s = str(q)
        if s.startswith('(false)') or s == 'false':
            return None
        if not s.startswith('{'):
            raise RuntimeError('Maude-SE: ' + s[:300])
        model = {}
        for name, val in re.findall(r'(\w+):(?:Integer|Boolean) \|-> \(?([-\w]+)\)?\.(?:Integer|Boolean)', s):
            model[name] = val == 'true' if val in ('true', 'false') else int(val)
        return model


# ---------------------------------------------------------------------------
# The search
# ---------------------------------------------------------------------------

def count(model, letter, n):
    return sum(1 for i in range(n) if model.get('%s%d' % (letter, i)) is True)


def sum_term(se, letter, n):
    if n == 0:
        return '0'
    return ' + '.join('(%s%d:Boolean ? 1 : 0)' % (letter, i) for i in range(n))


def goal(se, base, n):
    """RPO's goal, with models: every equation proved if possible; else
    the least number of contradicted equations, then the most proved, by
    binary search, each satisfiable call tightening the bound. Returns a
    model of the goal (None if it is unsatisfiable) and the goal itself (the
    constraints, as RPO's goal G)."""
    all_e = se.parse(' and '.join('E%d:Boolean' % i for i in range(n))) if n else None
    g = base + [all_e] if n else base
    m = se.check(g)
    if m is not None:
        return m, g
    m = se.check(base)
    if m is None:
        return None, base
    sum_c = sum_term(se, 'C', n)
    lo, hi = 0, count(m, 'C', n)
    while lo < hi:
        mid = (lo + hi) // 2
        r = se.check(base + [se.parse('%s <= %d' % (sum_c, mid))])
        if r is None:
            lo = mid + 1
        else:
            m, hi = r, count(r, 'C', n)
    base2 = base + [se.parse('%s <= %d' % (sum_c, lo))]
    sum_e = sum_term(se, 'E', n)
    lo, hi = count(m, 'E', n), n
    while lo < hi:
        mid = (lo + hi + 1) // 2
        r = se.check(base2 + [se.parse('%s >= %d' % (sum_e, mid))])
        if r is None:
            hi = mid - 1
        else:
            m, lo = r, count(r, 'E', n)
    return m, base2 + [se.parse('%s >= %d' % (sum_e, lo))]


READ = {'witnessed': 0, 'sat': 0, 'unsat': 0, 'untested': 0}


def read_pref(se, g, m, groups, pref, tieable=None, arity=None):
    """The order RPO reads (readStats, readOrder; readTies when tieable, the
    P indices of the free operators, is given), in its preference order,
    one candidate at a time, under the goal g, with the model m of g saving calls.
    Statuses: for each operator (groups), the first alternative L_j that
    can be true: true in the current model (no call), or tested (a call;
    if sat, its model becomes the current one); the last one without a
    test. Precedence, bottom-up: the first remaining operator (in pref) that
    can be below all the remaining ones: below them in the current model
    (no call), or tested; the last one without a test. Each decision is
    added to g. Returns the decisions as an SeModel."""
    g = list(g)
    vals = []
    i = 0
    while i < len(groups):
        k, alts = groups[i], groups[i + 1:i + 1 + groups[i]]
        i += 1 + k
        for a, j in enumerate(alts):
            if a == k - 1:
                READ['untested'] += 1
                break
            if m is not None and m.get('L%d' % j) is True:
                READ['witnessed'] += 1
                break
            if m is not None:
                r = se.check(g + [se.parse('L%d:Boolean' % j)])
                READ['sat' if r is not None else 'unsat'] += 1
                if r is not None:
                    m = r
                    break
        g.append(se.parse('L%d:Boolean' % j))
        vals.append('l(%d)' % j)
    if tieable is not None:
        return ' ; '.join(vals + read_ties(se, g, m, pref, tieable, arity)) or 'noVal'
    rest = list(pref)
    pos = 0
    while rest:
        for a, o in enumerate(rest):
            below = ' and '.join('P%d:Integer < P%d:Integer' % (o, o2) for o2 in rest if o2 != o)
            if a == len(rest) - 1 or not below:
                READ['untested'] += 1
                break
            if m is not None and all(m.get('P%d' % o, 0) < m.get('P%d' % o2, 0) for o2 in rest if o2 != o):
                READ['witnessed'] += 1
                break
            if m is not None:
                r = se.check(g + [se.parse(below)])
                READ['sat' if r is not None else 'unsat'] += 1
                if r is not None:
                    m = r
                    break
        if below:
            g += se.named(se.parse(below))
        vals.append('p(%d, %d)' % (o, pos))
        pos += 1
        rest.remove(o)
    return ' ; '.join(vals) or 'noVal'


def read_ties(se, g, m, pref, tieable, arity):
    """The precedence as RPO's readTies, with equivalent operators: the
    first remaining operator (in pref) that can be at most all the others
    gets the next number; it is alone if it can be strictly below all of
    them; otherwise each other free operator, in pref, shares its number
    with as many arguments only if it cannot be above it. Returns the
    p(i, k) decisions."""
    def holds(m, o, o2, strict):
        a, b = m.get('P%d' % o, 0), m.get('P%d' % o2, 0)
        return a < b if strict else a <= b
    vals, rest, pos = [], list(pref), 0
    while rest:
        for a, o in enumerate(rest):
            others = [x for x in rest if x != o]
            if a == len(rest) - 1 or not others:
                READ['untested'] += 1
                break
            if m is not None and all(holds(m, o, x, False) for x in others):
                READ['witnessed'] += 1
                break
            r = se.check(g + [se.parse(' and '.join('P%d:Integer <= P%d:Integer' % (o, x) for x in others))])
            READ['sat' if r is not None else 'unsat'] += 1
            if r is not None:
                m = r
                break
        others = [x for x in rest if x != o]
        group = [o]
        if others:
            g += se.named(se.parse(' and '.join('P%d:Integer <= P%d:Integer' % (o, x) for x in others)))
            below = ' and '.join('P%d:Integer < P%d:Integer' % (o, x) for x in others)
            ok = m is not None and all(holds(m, o, x, True) for x in others)
            if not ok:
                r = se.check(g + [se.parse(below)])
                READ['sat' if r is not None else 'unsat'] += 1
                if r is not None:
                    m, ok = r, True
            else:
                READ['witnessed'] += 1
            if ok:
                g += se.named(se.parse(below))
            else:
                for x in others:
                    lt = 'P%d:Integer < P%d:Integer' % (o, x)
                    tie = False
                    if o in tieable and x in tieable and arity[o] == arity[x] and not (m is not None and holds(m, o, x, True)):
                        r = se.check(g + [se.parse(lt)])
                        READ['sat' if r is not None else 'unsat'] += 1
                        if r is None:
                            tie = True
                        else:
                            m = r
                    if tie:
                        g.append(se.parse('P%d:Integer === P%d:Integer' % (o, x)))
                        group.append(x)
                    else:
                        g.append(se.parse(lt))
        vals += ['p(%d, %d)' % (x, pos) for x in group]
        pos += 1
        rest = [x for x in rest if x not in group]
    return vals


def se_model(model):
    """The model as an SeModel of se-rpo.maude: P values, true L variables."""
    vals = ['p(%s, %d)' % (k[1:], v) for k, v in sorted(model.items()) if k[0] == 'P']
    vals += ['l(%s)' % k[1:] for k, v in sorted(model.items()) if k[0] == 'L' and v is True]
    return ' ; '.join(vals) or 'noVal'


def split_learn(text):
    """learn(c u, TL) -> ((c, u), 'TL')."""
    m = re.match(r'learn\((\d+) (\d+), (.*)\)$', text, re.S)
    return (int(m.group(1)), int(m.group(2))), m.group(3)


def se_rpo(file, module, rounds=SMT_ROUNDS, verbose=False, exp=None, se=None, solver='z3', order='pref'):
    """SE-RPO on module, defined in file (or a list of files, loaded in that
    order); exp and se, sessions to reuse."""
    t0 = time.time()
    own = exp is None
    exp = exp or ExpMaude()
    se = se or MaudeSE(solver)
    calls0, secs0 = se.calls, se.seconds
    if not hasattr(exp, 'files'):
        exp.run('load %s' % (HERE / 'se-rpo.maude'))
        exp.files = set()
    for f in ([file] if isinstance(file, str) else file):
        if f not in exp.files:
            out = exp.run('load %s' % loadable(f))
            exp.files.add(f)
            bad = [l for l in out.splitlines() if l.startswith('Warning')]
            if bad and verbose:
                print('\n'.join(bad), file=sys.stderr)
    se.clear_cache()
    run = 'SE-RUN-' + re.sub(r'\W', '-', module)
    exp.run("fmod %s is pr SE-RPO-CORE . op PB : -> SmtProblem [memo] . "
            "eq PB = seProblem(upModule('%s, true)) . endfm" % (run, module))
    exp.module = run
    # As RPO[M]: the fragment is checked after MB2OS, and ID-REMOVE may fail.
    if exp.red("rpoSupported(rpoMb(upModule('%s, true)))" % module) not in ('true', '(true).Bool'):
        return {'module': module, 'error': 'unsupported: ' +
                exp.red("rpoUnsupportedMsg(rpoMb(upModule('%s, true)))" % module)}
    idfail = exp.red("seIdFail(upModule('%s, true))" % module)
    if idfail not in ('nil', '(nil).SystemMsgList'):
        return {'module': module, 'error': 'ID-REMOVE: ' + idfail}
    n = int(exp.red('seNEqs(PB)'))
    tb = time.time()
    # The base formula F as Base === F and Base, so that the converter
    # converts it once (se_converter.py caches definitions).
    base = [se.down("'_===_['Base:Boolean, %s]" % exp.red('seFormula(PB)')), se.parse('Base:Boolean')]
    t_formula = time.time() - tb
    learned_cache = {}

    def learn(k):
        if k not in learned_cache:
            score, tl = split_learn(exp.red('seLearn(PB, %s)' % k))
            learned_cache[k] = (score, tl)
        return learned_cache[k]

    nats = lambda t: [] if 'nil' in t else [int(x) for x in t.split()]
    if order == 'pref':
        groups = nats(exp.red('seGroups(PB)'))
        pref = nats(exp.red('sePref(PB)'))
        tieable = set(nats(exp.red('seTieable(PB)')))
        arity = dict(zip(pref, nats(exp.red('seArities(PB)'))))
    # Every P different (a total precedence), named so that it is converted once.
    distinct = se.named(se.down(exp.red('seDistinct(PB)')))

    def solve(constraints):
        # As RPO's smtOrder: the goal with a total precedence first; if some
        # equation is left unproved, again with equivalent operators allowed,
        # taken only if it proves more without contradicting more.
        m, g = goal(se, constraints + distinct, n)
        ties = False
        if m is not None and count(m, 'E', n) < n:
            mt, gt = goal(se, constraints, n)
            if mt is not None and count(mt, 'C', n) <= count(m, 'C', n) and count(mt, 'E', n) > count(m, 'E', n):
                m, g, ties = mt, gt, True
        if order == 'model':
            return se_model(m or {})
        return read_pref(se, g, m, groups, pref, tieable if ties else None, arity)

    # RPO's smtSolve and refine.
    solves = 1
    best = solve(base)
    extra, seen = [], set()
    k = 0
    while True:
        score, tl = learn(best)
        if score[1] == 0 or k >= rounds:
            break
        new = [t for t in se.downs(tl) if str(t) not in seen]
        if not new:
            break
        seen.update(str(t) for t in new)
        extra += new
        k += 1
        m = solve(base + extra)
        solves += 1
        if learn(m)[0] < score:
            best = m
    score, _ = learn(best)
    bm = best
    attrs = exp.red('seAttrs(seOrder(PB, %s))' % bm) if verbose else None
    # RPO[M]'s messages with that order: MB2OS, ID-REMOVE and UNRAVEL, the
    # equations not proved or contradicted, equivalent operators.
    msgs = exp.red("seResultMsgs(upModule('%s, false), seOrder(PB, %s))" % (module, bm))
    adv = ' '.join(re.findall(r'"(RPO:[^"]*)"', msgs))
    res = {'module': module, 'eqs': int(exp.red('rpoNEqs(getEqs(seOrder(PB, %s)))' % bm)),
           'unproved': score[1], 'contradicted': score[0], 'advisories': adv,
           'model': bm, 'solver': se.solver, 'reading': order, 'read_pref': dict(READ), 'solves': solves, 'rounds': k,
           'solver_calls': se.calls - calls0, 'solver_seconds': round(se.seconds - secs0, 3),
           'formula_seconds': round(t_formula, 3), 'seconds': round(time.time() - t0, 3)}
    if attrs is not None:
        res['order'] = attrs
    if own:
        exp.close()
    return res


def write_result(path, file, module, model):
    files = []
    for k, f in enumerate([file] if isinstance(file, str) else file):
        g = loadable(f)
        if g != f:              # f quits: its loadable copy, kept next to the result
            g2 = pathlib.Path(path).with_name('%s.input%d.maude' % (pathlib.Path(path).stem, k))
            g2.write_text(pathlib.Path(g).read_text())
            g = str(g2)
        files.append(g)
    pathlib.Path(path).write_text(
        '---- env -u MAUDE_LIB %s %s\n'
        '---- The result of SE-RPO on %s (written by se-rpo.py): the model of the\n'
        '---- last solve is applied without the solver.\n'
        'load %s\n%s\n'
        'fmod SE-RESULT is\n  pr SE-RPO-CORE .\n'
        '  op seResult : -> Module [memo] .\n'
        "  eq seResult = seOrder(seProblem(upModule('%s, true)), %s) .\n"
        '  op seStructuredResult : -> Module [memo] .\n'
        "  eq seStructuredResult = seStructured(upModule('%s, false), seResult) .\n"
        'endfm\n' % (EXP_MAUDE, path, module, HERE / 'se-rpo.maude',
                     '\n'.join('load ' + f for f in files),
                     module, model, module))


def deep(f, *a, **kw):
    """Run f in a thread with a large stack: Maude-SE's converter to z3 is
    recursive, and the formulas nest deeply (_and_ of Maude's Boolean is not
    associative)."""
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


def main():
    args = sys.argv[1:]
    as_json = '--json' in args
    args = [a for a in args if a not in ('-v', '--json')]
    rounds, out = SMT_ROUNDS, None
    if '--rounds' in args:
        i = args.index('--rounds'); rounds = int(args[i + 1]); del args[i:i + 2]
    order = 'pref'
    if '--order' in args:
        i = args.index('--order'); order = args[i + 1]; del args[i:i + 2]
    solver = 'z3'
    if '--solver' in args:
        i = args.index('--solver'); solver = args[i + 1]; del args[i:i + 2]
    if '--out' in args:
        i = args.index('--out'); out = args[i + 1]; del args[i:i + 2]
    if len(args) != 2:
        print(__doc__); sys.exit(2)
    file, module = str(pathlib.Path(args[0]).resolve()), args[1]
    r = se_rpo(file, module, rounds, verbose=not as_json, solver=solver, order=order)
    if as_json:
        import json
        print(json.dumps(r))
        return
    for k in ('module', 'eqs', 'unproved', 'contradicted', 'solves', 'rounds', 'solver_calls',
              'solver_seconds', 'formula_seconds', 'seconds', 'error'):
        if k in r:
            print('%s: %s' % (k, r[k]))
    if r.get('advisories'):
        print('advisories:', r['advisories'])
    if 'order' in r:
        print('order:', r['order'])
    if out and 'model' in r:
        write_result(out, file, module, r['model'])
        print('result written to', out)


if __name__ == '__main__':
    deep(main)
