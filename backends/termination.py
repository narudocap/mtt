#!/usr/bin/env python3
"""MTT 2.0's engine: from a Maude module to TPDB problems, by the routes of
MTT 1.5's transformations, and AProVE, MU-TERM and NaTT on all of them in
parallel.
mtt.py is the program; this module is its library.

A route is a chain of module transformers that preserve termination
downwards (if the result terminates, the module does), followed by a TPDB
problem. What is checked: the equations; with rules=True (mtt.py --all),
the equations and the rules of a system module together, the rules turned
into equations by RL2EQ. Every route starts with
    ID-REMOVE   identity attributes become equations, with the variants
and goes on with one way of removing the sorts:
    nosorts     NOSORTS: the sorts are forgotten (one sort U; every variable
                matches every term; memberships dropped, not with
                conditional memberships, whose conditions Maude evaluates;
                a membership condition t : s becomes Z := t, Z fresh;
                BOOL's if_then_else_fi, _==_ and _=/=_ get equations),
                then RL2EQ when the rules are checked (the frozen
                attributes are ignored: the rules, as equations, rewrite
                anywhere, which only adds rewrites)
    os2u        RL2EQ (rules checked), MB2OS (memberships and membership
                conditions become predicates; only when there are some) and
                OS2U (the sorts go into the names of the operators:
                Olveczky and Lysne, Lucas and Meseguer); only when it
                differs from nosorts: subsorts, memberships or ad-hoc
                overloading
and one way of handling the conditions, when there are some:
    (ctrs)      kept, as an oriented conditional system (not with assoc or
                comm axioms: no tool takes both)
    +unravel    UNRAVEL(all): every conditional equation becomes
                unconditional ones (Marchiori's unraveling)
and, on the nosorts routes, for the equations only (not with --all), the
strategy Maude follows, when that is sound (see strategy_routes):
    +innermost      (STRATEGY INNERMOST): every operator evaluates all its
                    arguments before the top (the default strategy);
                    equations only; BOOL's operators that nothing uses
                    (_and_, _or_, ... with their axioms) are left out
    +innermost+cs   innermost and context-sensitive: each strategy is a list
                    of arguments followed by one 0 (if_then_else_fi's,
                    strat (1 0), is): a step at the top only when the
                    arguments of the strategy are normal forms
    +cs             (STRATEGY CONTEXTSENSITIVE ...): the arguments of the
                    strategies as a replacement map
Each feasible route is built in its own Maude session, and its problem is
given to the tools that take it (AProVE takes at most one of conditions,
axioms and a strategy; MU-TERM does not take conditions or strategies with
axioms; NaTT takes neither conditions nor strategies), all in parallel, at
most --jobs tools at a time; the first YES wins and stops the others. A YES
proves termination (under Maude's strategy, for the strategy routes). A NO
says nothing about the module, since the transformations add rewrites,
except on the route nosorts when it changes nothing (see no_transfer): then
the answer is NO. With a YES or a NO comes the proof (proof_document,
no_proof_document): the route, why each of its steps is sound, the problem,
and the tool's proof.

Reading order: termination() at the end is the whole run. It loads the file
in a Maude session (class Maude) with tpdb.maude and the transformers, asks
analyse() for the module's features (from tpdbInfo, tpdbOps, tpdbEqs), lets
routes() choose the routes, and hands them to class Run, which builds each
route in a session of its own (build: the transformers; tpdb: the TPDB
text) and runs the tools on it (tool_command, verdict). The functions near
the top (signal_all ... stop_groups) only make sure that every process
started, containers included, is stopped with the run.
"""
import os, re, sys, json, time, signal, pathlib, subprocess, tempfile, threading

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import mttenv                                       # MAUDE, APROVE_JAR, JAVA, YICES2, DOCKER
from mttload import loadable                        # the user's file, without its quit

MUTERM_LOCAL = str(HERE / 'muterm-local.sh')    # MU-TERM in a container (Colima)
NATT_LOCAL = str(HERE / 'natt-local.sh')        # NaTT in a container (natt-docker/)
# The external tools MTT knows, in the order they are tried; each is used when
# it is installed (tool_missing), and none is required.
TOOLS = ('aprove', 'muterm', 'natt')
TOOL_NAMES = {'aprove': 'AProVE', 'muterm': 'MU-TERM', 'natt': 'NaTT'}
# AProVE calls Yices 1 (`yices -e FILE`, Yices 1's language); this folder has
# a `yices` that translates for Yices 2 (YICES2), put first on AProVE's PATH
# only, when there is a Yices 2 (without it, AProVE runs without SMT).
YICES1_SHIM = str(HERE / 'yices1-shim')
TRANSFORMERS = ['backends/tpdb.maude', 'rl2eq.maude', 'id-remove.maude', 'nosorts.maude', 'mb2os.maude',
                'os2u.maude', 'unravel.maude']
SENTINEL = "'mtt-end-of-output"
TRUE = ('true', '(true).Bool')
# BOOL's polymorphic built-ins: NOSORTS gives them equations (_==_ and
# _=/=_ give true or false, whatever their arguments; if_then_else_fi gives
# a branch, with strat (1 0))
BOOL_BUILTINS = {('if_then_else_fi', 3), ('_==_', 2), ('_=/=_', 2)}
# BOOL's operators defined by equations: left out of the innermost problems
# when nothing else reaches them (see analyse)
BOOL_OPS = {('_and_', 2), ('_or_', 2), ('_xor_', 2), ('not_', 1), ('_implies_', 2)}
GRACE = 3            # seconds the routes for full rewriting get after a YES under Maude's strategy


# ---------------------------------------------------------------------------
# Process groups: nothing MTT starts outlives it
# ---------------------------------------------------------------------------
# Every program MTT starts (Maude, AProVE, the container scripts) runs in a
# process group of its own, and MTT stops the group, not the process: AProVE
# leaves its solvers (minisat, yices through the shim) running when it
# reaches its own time limit, and they stay in its group. So does a container
# script's `docker run`, but the container itself is not in the group: it is
# named TOOL-PID-..., after the script's PID, and killed by that name.
#   register    a group is started: it is listed in _GROUPS and told to the
#               guard;
#   release     its leader has ended: what is left of the group is killed
#               (and, after a forced stop, its containers), and it is
#               unlisted;
#   stop_groups every listed group is stopped (SIGTERM, then SIGKILL); on
#               SIGTERM, SIGINT and SIGHUP (install_signal_handlers);
#   the guard   a process of its own session that holds the list too, and
#               stops what is left of it when MTT ends, however it ends
#               (even by SIGKILL), since its stdin then closes.

_GROUPS = {}                     # pgid -> tool ('maude', 'aprove', 'muterm', 'natt')
_GROUPS_LOCK = threading.Lock()
_GUARD = None
CONTAINER_TOOLS = ('muterm', 'natt')

GUARD = r'''
import os, sys, time, signal, subprocess
signal.signal(signal.SIGHUP, signal.SIG_IGN)
signal.signal(signal.SIGINT, signal.SIG_IGN)
docker, context = sys.argv[1], sys.argv[2]
groups = {}
for line in sys.stdin:
    w = line.split()
    if len(w) == 2 and w[0] == '+':
        groups[int(w[1].split(':')[0])] = w[1].split(':')[1]
    elif len(w) == 2 and w[0] == '-':
        groups.pop(int(w[1]), None)
if not groups:
    sys.exit(0)
def signal_all(sig):
    alive = False
    for g in groups:
        try:
            os.killpg(g, sig); alive = True
        except (ProcessLookupError, PermissionError):
            pass
    return alive
if signal_all(signal.SIGTERM):
    time.sleep(3)
    signal_all(signal.SIGKILL)
prefixes = tuple('%s-%d-' % (t, g) for g, t in groups.items() if t in ('muterm', 'natt'))
if prefixes:
    env = dict(os.environ)
    if context:
        env['DOCKER_CONTEXT'] = context
    try:
        names = subprocess.run([docker, 'ps', '--format', '{{.Names}}'], env=env, capture_output=True,
                               text=True, timeout=30).stdout.split()
        mine = [n for n in names if n.startswith(prefixes)]
        if mine:
            subprocess.run([docker, 'kill'] + mine, env=env, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass
'''


def _docker_env():
    env = dict(os.environ)
    if which('colima'):
        env['DOCKER_CONTEXT'] = 'colima'
    return env


def _tell_guard(line):
    global _GUARD
    try:
        if _GUARD is None:
            _GUARD = subprocess.Popen([sys.executable, '-I', '-c', GUARD, mttenv.get('DOCKER') or 'docker',
                                       _docker_env().get('DOCKER_CONTEXT', '')],
                                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        _GUARD.stdin.write(line + '\n')
        _GUARD.stdin.flush()
    except (OSError, ValueError):
        pass


def register(p, tool):
    """p (a Popen started with start_new_session=True) leads a group to stop."""
    p.mtt_tool = tool
    with _GROUPS_LOCK:
        _GROUPS[p.pid] = tool
        _tell_guard('+ %d:%s' % (p.pid, tool))


def _kill_containers(prefixes):
    try:
        env = _docker_env()
        names = subprocess.run([mttenv.get('DOCKER') or 'docker', 'ps', '--format', '{{.Names}}'], env=env,
                               capture_output=True, text=True, timeout=30).stdout.split()
        mine = [n for n in names if n.startswith(tuple(prefixes))]
        if mine:
            subprocess.run([mttenv.get('DOCKER') or 'docker', 'kill'] + mine, env=env,
                           capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass


def release(p, containers=False):
    """p's leader has ended (or been killed): kill what is left of its
    group, and with containers=True its containers, and unlist it. A
    process group's ID is not reused while any process is in it, so the
    SIGKILL reaches only what p left."""
    with _GROUPS_LOCK:
        tool = _GROUPS.pop(p.pid, None)
    if tool is None:
        return
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    if containers and tool in CONTAINER_TOOLS:
        _kill_containers(['%s-%d-' % (tool, p.pid)])
    with _GROUPS_LOCK:
        _tell_guard('- %d' % p.pid)


def stop_groups():
    """Stop every listed group: SIGTERM (the container scripts' traps kill
    their containers), then SIGKILL 3 s later, and the containers left."""
    with _GROUPS_LOCK:
        groups = dict(_GROUPS)
    alive = False
    for g in groups:
        try:
            os.killpg(g, signal.SIGTERM)
            alive = True
        except (ProcessLookupError, PermissionError):
            pass
    if alive:
        time.sleep(3)
    for g in groups:
        try:
            os.killpg(g, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    prefixes = ['%s-%d-' % (t, g) for g, t in groups.items() if t in CONTAINER_TOOLS]
    if prefixes:
        _kill_containers(prefixes)
    with _GROUPS_LOCK:
        for g in groups:
            _GROUPS.pop(g, None)
            _tell_guard('- %d' % g)


def install_signal_handlers():
    """On SIGTERM, SIGINT and SIGHUP: stop every group, then exit (128 +
    the signal). From the main thread only."""
    def handler(sig, frame):
        stop_groups()
        os._exit(128 + sig)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, handler)


# ---------------------------------------------------------------------------
# A Maude session
# ---------------------------------------------------------------------------

class Maude:
    """A Maude process (MAUDE, without MAUDE_LIB) that takes commands and
    gives back what they print."""
    def __init__(self):
        env = dict(os.environ)
        env.pop('MAUDE_LIB', None)
        self.p = subprocess.Popen([mttenv.maude(), '-no-banner', '-no-advise', '-no-tecla'],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, bufsize=1, env=env, cwd=str(ROOT), start_new_session=True)
        register(self.p, 'maude')
        self.module = 'TPDB-OUT'

    def run(self, text):
        self.p.stdin.write(text + '\nred in QID : %s .\n' % SENTINEL)
        self.p.stdin.flush()
        out = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('Maude ended:\n' + ''.join(out)[-2000:])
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
        return r[1:-1].replace('\\"', '"')

    def load(self, file):
        """Load the transformers and the user's file; the warnings Maude
        gives on the file."""
        self.run('\n'.join('load %s' % (ROOT / f) for f in TRANSFORMERS))
        out = self.run('load %s' % loadable(file))
        return [l for l in out.splitlines() if l.startswith('Warning')]

    def kill(self):
        release(self.p)

    def close(self):
        try:
            self.p.stdin.write('quit\n')
            self.p.stdin.flush()
            self.p.wait(5)
        except Exception:
            pass
        self.kill()


def big_stack():
    """The largest stack allowed, for the Maude sessions (inherited): the
    transformed modules are large, and Maude's metalevel recursion deep."""
    import resource
    soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
    try:
        resource.setrlimit(resource.RLIMIT_STACK, (hard, hard))
    except (ValueError, OSError):
        pass


# ---------------------------------------------------------------------------
# s-expressions, operators
# ---------------------------------------------------------------------------

def sexprs(text):
    """The top-level s-expressions of text: lists of tokens and lists; a
    token that starts with '(' opens a list, whose head is the rest of it."""
    out, stack, cur = [], [], None
    for tok in text.split():
        if tok.startswith('('):
            if cur is not None:
                stack.append(cur)
            cur = [tok[1:]] if len(tok) > 1 else []
        elif tok == ')':
            done, cur = cur, (stack.pop() if stack else None)
            if cur is None:
                out.append(done)
            else:
                cur.append(done)
        else:
            cur.append(tok)
    return out


def subterms(trees):
    """The applications in the (rule ...) and (crule ...) trees: lists
    whose head is an operator."""
    out = []

    def walk(t):
        if isinstance(t, list):
            if t and isinstance(t[0], str) and t[0] not in ('rule', 'crule', 'match', 'eq', 'mb'):
                out.append(t)
            for x in t[1:]:
                walk(x)
    for t in trees:
        walk(t)
    return out


class Op:
    """The declarations of one name and arity, merged: in a problem without
    sorts they are one operator."""
    def __init__(self, name, arity):
        self.name, self.arity = name, arity
        self.decls = []          # (flags, strat, frozen, kinds)

    def add(self, flags, strat, frozen, kinds):
        self.decls.append((flags, strat, frozen, kinds))

    @property
    def assoc(self):
        return any('a' in d[0] for d in self.decls)

    @property
    def comm(self):
        return any('c' in d[0] for d in self.decls)

    @property
    def conflict(self):
        """Some declarations assoc or comm, others not: they cannot be one
        operator with a theory."""
        return len({('a' in d[0], 'c' in d[0]) for d in self.decls}) > 1

    @property
    def adhoc(self):
        """Overloaded on different kinds (not only subsort overloading)."""
        return len({d[3] for d in self.decls}) > 1

    def strats(self):
        """The strategy of each declaration (None: the default, every
        argument, then the top), as Maude follows it: BOOL's
        if_then_else_fi has strat (1 0)."""
        out = []
        for flags, strat, frozen, kinds in self.decls:
            if (self.name, self.arity) in BOOL_BUILTINS and 'special' in flags and self.name == 'if_then_else_fi':
                strat = [1, 0]
            out.append(strat)
        return out

    def mu(self):
        """The replacement map: the arguments the strategies evaluate (the
        union over the declarations); an operator without strat attribute
        has every argument (Maude's default, strat (1 ... n 0))."""
        out = set()
        for strat in self.strats():
            out |= set(range(1, self.arity + 1)) if strat is None else {abs(i) for i in strat if i != 0}
        return out

    def eager(self):
        """Every argument evaluated before the top: Maude's default
        strategy, whatever the order of the arguments."""
        return all(s is None or (s[-1:] == [0] and 0 not in s[:-1] and set(s[:-1]) == set(range(1, self.arity + 1)))
                   for s in self.strats())

    def innermost_cs(self):
        """A list of arguments, then the top once: a step at the top only
        when the arguments of the strategy are normal forms (innermost
        context-sensitive rewriting)."""
        return all(s is None or (s[-1:] == [0] and 0 not in s[:-1] and len(set(s[:-1])) == len(s) - 1
                                 and all(i > 0 for i in s[:-1])) for s in self.strats())


def parse_ops(text):
    ops = {}
    for tree in sexprs(text):
        _, name, arity, *flags = tree
        arity = int(arity)
        strat = frozen = None
        kinds, fl = '', set()
        for f in flags:
            if f.startswith('strat:'):
                strat = [int(x) for x in f.split(':')[1:]]
            elif f.startswith('frozen:'):
                frozen = [int(x) for x in f.split(':')[1:]]
            elif f.startswith('kinds:'):
                kinds = f[len('kinds:'):]
            else:
                fl.add(f)
        ops.setdefault((name, arity), Op(name, arity)).add(fl, strat, frozen or [], kinds)
    return ops


# ---------------------------------------------------------------------------
# The module: features and scope
# ---------------------------------------------------------------------------

def analyse(sess, module, rules):
    """The features of the module, whether it is in scope, and the
    operators of its flattened form."""
    if sess.red("upModule('%s, false) :: Module" % module) not in TRUE:
        raise RuntimeError('no module %s in the file' % module)
    q = "upModule('%s, true)" % module
    toks = sess.string('tpdbInfo(%s)' % q).split()
    f = {toks[i]: toks[i + 1] for i in range(0, len(toks), 2)}
    feats = {k: (v == 'true' if k == 'ids' else int(v)) for k, v in f.items()}
    feats['system'] = sess.red("upModule('%s, false) :: FModule" % module) not in TRUE
    feats['rules'] = rules and feats['system'] and feats['rls'] + feats['crls'] > 0
    ops = parse_ops(sess.string('tpdbOps(%s)' % q))
    # the operators the statements use (an assoc one flattened counts as
    # binary); the features that matter are theirs
    text = sess.string('tpdbEqs(%s)' % q) + (sess.string('tpdbRules(%s)' % q) if feats['rules'] else '')
    trees = sexprs(text)

    def keys(ts):
        out = set()
        for t in subterms(ts):
            k = (t[0], len(t) - 1)
            out.add(k if k in ops or (t[0], 2) not in ops else (t[0], 2))
        return out
    used = keys(trees)
    uops = {k: o for k, o in ops.items() if k in used}
    feats['axioms'] = any(o.assoc or o.comm for o in uops.values())
    feats['axioms_own'] = any((o.assoc or o.comm) and k not in BOOL_OPS for k, o in uops.items())   # not BOOL's
    # BOOL's operators that nothing reaches: the symbols of the statements
    # that are not BOOL's, closed under the equations of BOOL's operators
    # (their right sides); the others' equations can be left out of an
    # innermost problem (see strategy_routes). Not when the module adds
    # equations to BOOL's operators.
    bool_eqs = {' '.join(map(str, [t])) for t in sexprs(sess.string("tpdbEqs(upModule('BOOL, true))"))}
    root = lambda t: (t[1][0], len(t[1]) - 1) if isinstance(t[1], list) else None
    norm = lambda k: k if k in ops or (k[0], 2) not in ops else (k[0], 2)
    own = [t for t in trees if ' '.join(map(str, [t])) not in bool_eqs]
    boolt = [t for t in trees if ' '.join(map(str, [t])) in bool_eqs]
    unused = set()
    if not any(root(t) and norm(root(t)) in BOOL_OPS for t in own):
        reached = keys(own)
        while True:
            more = keys([t for t in boolt if root(t) and norm(root(t)) in reached]) - reached
            if not more:
                break
            reached |= more
        unused = {k for k in BOOL_OPS if k in ops and k not in reached}
    feats['bool_unused'] = sorted('%s/%d' % k for k in unused)
    kept = keys([t for t in trees if not (root(t) and norm(root(t)) in unused)])
    feats['axioms_innermost'] = any(o.assoc or o.comm for k, o in ops.items() if k in kept)
    feats['adhoc'] = sorted({o.name for o in uops.values() if o.adhoc})
    feats['strat'] = sorted({o.name for o in uops.values() if any(d[1] is not None for d in o.decls)})
    # the strategies Maude follows: every operator eager (innermost), or
    # each a list of arguments followed by the top (innermost
    # context-sensitive), or some argument never evaluated (context-sensitive)
    feats['lazy'] = sorted({o.name for o in uops.values() if not o.eager()})
    feats['not_innermost_cs'] = sorted({o.name for o in uops.values() if not o.innermost_cs()})
    feats['restricted'] = sorted({o.name for o in uops.values()
                                  if o.mu() != set(range(1, o.arity + 1))})
    # BOOL's polymorphic built-ins that the statements use: they are given
    # rules (see tpdb). Any other built-in operator with arguments (special
    # attribute) in the flattened module, used or not, puts it out of scope:
    # C++ code evaluates it, and no rules model it
    feats['builtins'] = sorted(k[0] for k, o in uops.items()
                               if k in BOOL_BUILTINS and any('special' in d[0] for d in o.decls))
    specials = sorted({k[0] for k, o in ops.items()
                       if k not in BOOL_BUILTINS and any('special' in d[0] for d in o.decls)})
    # iter: f^n(t) stands for n applications of f; mainly NAT's s_, already out
    iters = sorted({k[0] for k, o in ops.items() if any('iter' in d[0] for d in o.decls)})
    feats['no_transfer'] = no_transfer(feats, ops, trees)
    # BOOL's _==_ and _=/=_ are in the module (BOOL included, as by default)
    feats['bool_specials'] = any('special' in d[0] for k in (('_==_', 2), ('_=/=_', 2)) if k in ops
                                 for d in ops[k].decls)
    scope = []
    if specials:
        scope.append('built-in operators with arguments (special attribute) in the module or its '
                     'imports, evaluated by C++ code, not by equations: %s' % ' '.join(specials))
    if iters:
        scope.append('operators with the iter attribute in the module or its imports: %s'
                     % ' '.join(iters))
    n = feats['varlhseqs'] + (feats['varlhsrls'] if feats['rules'] else 0)
    if n:
        scope.append('%d statement%s whose left side is a variable (it rewrites every term of its kind)'
                     % (n, '' if n == 1 else 's'))
    return feats, scope, uops


def no_transfer(feats, ops, trees):
    """Why a NO on route nosorts would be about the transformed system and
    not the module (empty: it is the module's). A NO carries over when the
    route changes nothing and the TPDB problem adds no rewrites:
      - NOSORTS is the identity: one sort, no memberships, no operator
        declared at the kind (with one, a variable of the sort would match
        the terms of the kind that have no sort), no special operator with
        arguments (BOOL's _==_ and _=/=_ get equations that give both
        results); no identities (no ID-REMOVE);
      - the writing adds no rewrites: no owise equations (written as
        ordinary ones), no matching condition whose pattern has a defined
        operator (t -> p reaches instances of p that are not normal forms);
        an equality u = v is written as a join u -> Z, v -> Z, which
        differs from Maude's (a common normal form) only when Z has no
        normal form, and then evaluating the condition does not end either;
      - with --all, no frozen arguments (RL2EQ ignores them).
    A tool's NO on a conditional problem is then operational
    non-termination of the module's statements, taken in any order."""
    out = []
    if feats['sorts'] != 1:
        out.append('%d sorts' % feats['sorts'])
    if feats['kindops']:
        out.append('operators declared at the kind')
    if feats['mbs'] + feats['cmbs']:
        out.append('memberships')
    if any('special' in d[0] for o in ops.values() for d in o.decls):
        out.append('special operators with arguments')
    if feats['ids']:
        out.append('identities')
    if feats['owise']:
        out.append('owise equations')
    if feats['rules'] and any(d[2] for o in ops.values() for d in o.decls):
        out.append('frozen arguments')
    # the defined operators: the tops of the left sides
    defined = {(t[1][0], len(t[1]) - 1) for t in trees if isinstance(t[1], list)}
    pats = [c[1] for t in trees if t[0] == 'crule' for c in t[3:] if c[0] == 'match']
    if any(isinstance(u, list) and (u[0], len(u) - 1) in defined for u in subterms(pats)):
        out.append('a matching condition whose pattern has a defined operator')
    return out


def describe(feats):
    f = feats
    plural = lambda n, w: '%d %s%s' % (n, w, '' if n == 1 else 's')
    parts = [plural(f['eqs'] + f['ceqs'], 'equation') + (' (%d conditional)' % f['ceqs'] if f['ceqs'] else '')]
    if f['system']:
        if f['rules']:
            parts.append(plural(f['rls'] + f['crls'], 'rule') + (' (%d conditional)' % f['crls'] if f['crls'] else ''))
        else:
            parts.append('rules not checked (--all checks them)')
    if f['mbs'] + f['cmbs']:
        parts.append(plural(f['mbs'] + f['cmbs'], 'membership'))
    if f['subsorts']:
        parts.append('subsorts')
    if f['ids']:
        parts.append('identities')
    if f['axioms']:
        parts.append('assoc/comm axioms')
    if f['owise']:
        parts.append('%d owise (taken as ordinary equations)' % f['owise'])
    if f['builtins']:
        parts.append('built-ins %s' % ' '.join(f['builtins']))
    if f.get('lazy'):
        parts.append('lazy strategies (%s)' % ' '.join(f['lazy']))
    return ', '.join(parts)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

class Route:
    def __init__(self, sorts, unravel=False, strategy='full'):
        self.sorts, self.unravel, self.strategy = sorts, unravel, strategy

    @property
    def name(self):
        return self.sorts + ('+unravel' if self.unravel else '') + \
            ('' if self.strategy == 'full' else '+' + self.strategy)

    def steps(self, feats):
        s = ['ID-REMOVE'] if feats['ids'] else []
        if self.sorts == 'nosorts':
            s.append('NOSORTS')
            if feats['rules']:
                s.append('RL2EQ')
        else:
            if feats['rules']:
                s.append('RL2EQ')
            if feats['mbs'] + feats['cmbs'] + feats['mbconds']:
                s.append('MB2OS')
            s.append('OS2U')
        if self.unravel:
            s.append('UNRAVEL(all)')
        return s


ROUTE_NAMES = ['nosorts', 'nosorts+unravel', 'os2u', 'os2u+unravel', 'nosorts+innermost',
               'nosorts+innermost+cs', 'nosorts+cs', 'nosorts+unravel+cs']


def routes(feats, ops):
    """The feasible routes, and why the others are left out."""
    out, why = [], {}
    mbs = feats['mbs'] + feats['cmbs'] + feats['mbconds']
    conditional = feats['ceqs'] > 0 or (feats['rules'] and feats['crls'] > 0)
    nosorts_ok = feats['cmbs'] == 0
    if not nosorts_ok:
        why['nosorts'] = 'conditional memberships (their conditions are evaluated)'
    os2u_differs = feats['subsorts'] > 0 or mbs > 0 or bool(feats['adhoc']) or not nosorts_ok
    if not os2u_differs:
        why['os2u'] = 'no subsorts, memberships or ad-hoc overloading: the same problem as nosorts'
    elif feats['builtins']:
        why['os2u'] = 'OS2U does not take the polymorphic built-ins (%s)' % ' '.join(feats['builtins'])
        os2u_differs = False
    for sorts, ok in (('nosorts', nosorts_ok), ('os2u', os2u_differs)):
        if not ok:
            continue
        cond = conditional or (sorts == 'os2u' and mbs > 0)
        if cond:
            if feats['axioms']:
                why[sorts] = 'conditions and assoc/comm axioms together: no tool takes both'
            else:
                out.append(Route(sorts))
            out.append(Route(sorts, True))
        else:
            out.append(Route(sorts))
            why[sorts + '+unravel'] = 'no conditions'
    if nosorts_ok:
        strategy_routes(feats, conditional, out, why)
    return out, why


def strategy_routes(feats, conditional, out, why):
    """Maude's strategies, on the nosorts routes. Maude evaluates an
    equation's left side once the arguments its strategy lists before a 0
    are normal forms; an operator without strat attribute evaluates all of
    them (strat (1 ... n 0)). So:
      - when every operator evaluates every argument before the top, each
        of Maude's steps is innermost: innermost termination of the
        problem implies Maude's (+innermost);
      - when each strategy is a list of arguments followed by one 0 (as
        if_then_else_fi's, strat (1 0)), each of Maude's steps rewrites at
        an argument of the strategies, with those of the strategy below it
        in normal form: an innermost context-sensitive step, with the
        arguments of the strategies as replacement map (+innermost+cs);
      - otherwise (strat (1 0 2 0), an argument evaluated after the top),
        each step is still a context-sensitive one (+cs).
    Innermost termination does not imply termination under a lazy
    strategy: with f(a) = f(a), a = b and f with strat (0), f(a) is
    innermost terminating (a is evaluated first), and loops in Maude.
    The innermost routes need the steps of the problem to be Maude's: no
    rules (Maude rewrites with rules anywhere), and nothing that makes the
    problem rewrite where Maude does not, since a redex of the problem below
    one of Maude's would make Maude's step not innermost: no subsorts or
    memberships, identities, ad-hoc overloading, axioms (but BOOL's: the
    equations of _and_, _or_, ... are left out of the +innermost problem
    when nothing else reaches them; see analyse). And no conditions
    (no tool takes them with a strategy).
    With rules (--all), no strategy route: the frozen attributes are
    ignored, so the rules, as equations, rewrite in every argument, and no
    replacement map restricts anything."""
    inn = []
    if feats['rules']:
        inn.append('rules (Maude rewrites with rules at any position not frozen)')
    if feats['subsorts'] or feats['mbs'] + feats['cmbs'] + feats['mbconds']:
        inn.append('subsorts or memberships')
    if feats['ids']:
        inn.append('identities')
    if feats['adhoc']:
        inn.append('ad-hoc overloading')
    if conditional:
        inn.append('conditions')
    common = list(inn)
    if feats['lazy']:
        inn.append('strategies that leave arguments for after the top (%s)' % ' '.join(feats['lazy']))
    if feats['axioms_innermost']:
        inn.append('assoc/comm axioms')
    if inn:
        why['nosorts+innermost'] = 'not sound with ' + ', '.join(inn)
    else:
        out.append(Route('nosorts', False, 'innermost'))
    ics = list(common)
    if feats['rules']:
        why['nosorts+innermost+cs'] = 'not sound with ' + ', '.join(ics)
    elif not feats['lazy']:
        why['nosorts+innermost+cs'] = 'every operator evaluates all its arguments: +innermost'
    else:
        if feats['not_innermost_cs']:
            ics.append('strategies with an argument after the top (%s)' % ' '.join(feats['not_innermost_cs']))
        if feats['axioms']:
            ics.append('assoc/comm axioms')
        if ics:
            why['nosorts+innermost+cs'] = 'not sound with ' + ', '.join(ics)
        else:
            out.append(Route('nosorts', False, 'innermost+cs'))
    if feats['rules']:
        why['nosorts+cs'] = 'rules: the frozen attributes are ignored, every argument is rewritten'
    elif not feats['restricted']:
        why['nosorts+cs'] = 'no strategy leaves an argument unevaluated'
    elif feats['axioms']:
        why['nosorts+cs'] = 'assoc/comm axioms'
    else:
        out.append(Route('nosorts', conditional, 'cs'))


def select(rs, names):
    """The routes of rs named in names (comma-separated)."""
    want = [n.strip() for n in names.split(',') if n.strip()]
    bad = [n for n in want if n not in ROUTE_NAMES]
    if bad:
        raise ValueError('unknown routes %s (known: %s)' % (', '.join(bad), ', '.join(ROUTE_NAMES)))
    return [r for r in rs if r.name in want]


def build(sess, module, route, feats):
    """Apply the transformers of the route; the name of the last module."""
    cur = module
    for k, step in enumerate(route.steps(feats)):
        name = 'MTT-%s-%d' % (re.sub(r'\W', '-', route.name), k)
        expr = 'UNRAVEL[%s](all)' % cur if step == 'UNRAVEL(all)' else '%s[%s]' % (step, cur)
        out = sess.run('make %s is %s endm' % (name, expr))
        # a warning alone (OS2U's on built-ins it drops) is not a failure
        if sess.red("upModule('%s, false) :: Module" % name) not in TRUE:
            raise RuntimeError('%s failed: %s' % (expr, out.strip()[-800:]))
        cur = name
    return cur


# ---------------------------------------------------------------------------
# The TPDB problem
# ---------------------------------------------------------------------------

class Names:
    """Names of the TPDB file: letters and digits; the original name
    without its other characters (s_ is s), when that is free; otherwise
    with a number (f1, x2, ...). Operators and variables share them."""
    def __init__(self):
        self.map, self.used = {}, set()

    WORDS = {'+': 'plus', '-': 'minus', '*': 'times', '/': 'div', '<': 'lt', '>': 'gt', '=': 'eq',
             ':': 'cons', ';': 'semi', '&': 'amp', '|': 'bar', '^': 'hat', '~': 'tilde', '!': 'bang',
             '.': 'dot', ',': 'comma', '$': 'dollar', '#': 'hash', '%': 'pct', '@': 'at', '?': 'q'}

    def __call__(self, key, original, prefix):
        if key not in self.map:
            base = re.sub(r'[^A-Za-z0-9]', '', original)
            if not base and original.strip('_'):      # _+_ is plus, _==_ eqeq, _=/=_ eqdiveq
                base = ''.join(self.WORDS.get(c, '') for c in original)
            if not base or not base[0].isalpha():
                base = (prefix if prefix == 'x' or not base else 'n') + base
            name, k = base, 1
            while name in self.used:
                k += 1
                name = '%s%d' % (base, k)
            self.map[key] = name
            self.used.add(name)
        return self.map[key]


def tpdb(ops_text, eqs_text, strategy='full', drop=()):
    """The TPDB problem of a module given by tpdbOps and tpdbEqs: rules,
    conditional (CONDITIONTYPE ORIENTED) or with a THEORY, and a STRATEGY,
    whose replacement map comes from the strat attributes (NOSORTS and RL2EQ
    make Maude's strategies explicit). The equations whose left side has an
    operator of drop at the top are left out.
    A matching condition U := V is the oriented condition V -> U; an equality
    U = V is U -> V when V has no defined symbol (every instance by normal
    forms, as Maude binds variables, is a normal form: the condition is
    reachability), V -> U when U has none, and U -> Z, V -> Z (Z fresh)
    otherwise; a membership condition T : S is T -> Z, Z fresh (the sort is
    not tested, but T is evaluated). Returns the problem and a summary."""
    ops = parse_ops(ops_text)
    # TPDB names for operators (fn) and variables (var); UNRAVEL's U1-... keep their U1
    names = Names()
    fn = lambda name, arity: names(('f', name, arity), name.split('-')[0] if name.startswith('U') and
                                   re.match(r'U\d+-', name) else name, 'f')
    variables, fresh = set(), [0]

    def var(v):
        n = names(('v', v), v.split(':')[0], 'x')
        variables.add(n)
        return n

    def key(t):
        """The operator of a term (an assoc one is flattened)."""
        n = len(t) - 1
        if (t[0], n) not in ops and n > 2 and (t[0], 2) in ops and ops[(t[0], 2)].assoc:
            return (t[0], 2)
        return (t[0], n)

    def show(t):
        if isinstance(t, str):                     # ?X:S, a variable
            return var(t[1:])
        k = key(t)
        f, args = fn(*k), t[1:]
        if not args:
            return f
        if k[1] == 2 and len(args) > 2:             # flattened assoc: binary
            r = show(args[0])
            for x in args[1:]:
                r = '%s(%s,%s)' % (f, r, show(x))
            return r
        return '%s(%s)' % (f, ','.join(show(x) for x in args))

    # the statements, as (rule L R) / (crule L R C1 ... Cn) trees; defined: the tops of the left sides
    eqs = [e for e in sexprs(eqs_text) if isinstance(e[1], str) or key(e[1]) not in drop]
    defined = {key(e[1]) for e in eqs if not isinstance(e[1], str)}

    def irreducible(t):
        return isinstance(t, str) or (key(t) not in defined and all(irreducible(x) for x in t[1:]))

    def z():
        fresh[0] += 1
        return var('Z%d:Z' % fresh[0])

    def cond(c):
        """A condition as oriented conditions (see the docstring)."""
        if c[0] == 'match':
            return ['%s -> %s' % (show(c[2]), show(c[1]))]
        if c[0] == 'mb':
            return ['%s -> %s' % (show(c[1]), z())]
        u, v = c[1], c[2]
        if irreducible(v):
            return ['%s -> %s' % (show(u), show(v))]
        if irreducible(u):
            return ['%s -> %s' % (show(v), show(u))]
        zz = z()
        return ['%s -> %s' % (show(u), zz), '%s -> %s' % (show(v), zz)]

    lines, conditional = [], False
    for tree in eqs:
        kind, l, r, *cs = tree
        line = '  %s -> %s' % (show(l), show(r))
        if cs:
            conditional = True
            line += ' | ' + ', '.join(x for c in cs for x in cond(c))
        lines.append(line)
    # the axioms of the operators used, then the header: CONDITIONTYPE, VAR, THEORY, STRATEGY
    used = {k for k in names.map if k[0] == 'f'}
    theory = []
    for (_, name, arity) in sorted(used):
        o = ops.get((name, arity))
        if o is None:
            continue
        f = fn(name, arity)
        if o.assoc and o.comm:
            theory.append('(AC %s)' % f)
        elif o.comm:
            theory.append('(C %s)' % f)
        elif o.assoc:
            theory.append('(A %s)' % f)
    if conditional and theory:
        raise RuntimeError('conditions and axioms together')
    out = '(CONDITIONTYPE ORIENTED)\n' if conditional else ''
    out += '(VAR %s)\n' % ' '.join(sorted(variables))
    if theory:
        out += '(THEORY %s)\n' % ' '.join(theory)
    if strategy in ('innermost', 'innermost+cs'):
        out += '(STRATEGY INNERMOST)\n'
    if strategy in ('cs', 'innermost+cs'):
        mus = []
        for (_, name, arity) in sorted(used):
            o = ops.get((name, arity))
            mu = sorted(o.mu()) if o is not None else range(1, arity + 1)
            mus.append('(%s)' % ' '.join([fn(name, arity)] + [str(i) for i in mu]))
        out += '(STRATEGY CONTEXTSENSITIVE\n  %s\n)\n' % '\n  '.join(mus)
    out += '(RULES\n%s\n)\n' % '\n'.join(lines)
    symbols = sorted((names.map[k], k[1], k[2]) for k in used)
    return out, {'rules': len(lines), 'conditional': conditional, 'theory': bool(theory), 'strategy': strategy,
                 'symbols': symbols}


# ---------------------------------------------------------------------------
# The proof
# ---------------------------------------------------------------------------

# Why each step preserves termination downwards: if what it gives
# terminates, what it takes does (docs/routes.md has the details).
STEP_WHY = {
    'ID-REMOVE': 'The identity attributes become equations (f(e, x) = x, ...), and each equation '
                 'is added its variants modulo the identities (Duran, Lucas, Meseguer 2009): '
                 'rewriting modulo the axioms with the identities terminates if rewriting with the '
                 'result modulo the other axioms does.',
    'NOSORTS': 'The sorts are forgotten: one sort, every variable matches every term, the '
               'overloads of an operator are one operator, with the union of their axioms and of '
               'their strategies; memberships are dropped and a membership condition t : s '
               'becomes Z := t (t is still evaluated). Every rewrite of the module is a rewrite '
               'of the result.',
    'RL2EQ': 'The rules become equations (a rewrite condition u => v the matching condition '
             'v := u), and the frozen attributes are ignored: every rewrite with the equations '
             'and the rules is a rewrite with the equations of the result.',
    'MB2OS': 'The sorts given by memberships are tested by predicates (Lucas, Meseguer 2008): '
             'each equation gets the conditions on the sorts of its variables, and the result '
             'rewrites at least where the module does.',
    'OS2U': 'The sorts go into the names of the operators (Olveczky, Lysne 1996; Lucas, '
            'Meseguer 2008): each equation becomes its specializations to the sorts below those of '
            'its variables, and coercions relabel a term whose argument gets a smaller sort; '
            'every rewrite of the module is simulated by the result.',
    'UNRAVEL(all)': 'Each conditional equation becomes unconditional ones over fresh operators '
                    'that evaluate its conditions (unraveling: Marchiori 1996, Ohlebusch 2002): '
                    'termination of the result implies the operational termination of the '
                    'conditional equations (Lucas, Marche, Meseguer 2005).',
}

WRITER_WHY = ('The equations are written as rules, from left to right, with their conditions as '
              'oriented conditions (a matching condition u := v as v -> u; an equality u = v as '
              'u -> v when v has no defined symbol, as a join u -> Z, v -> Z otherwise), their '
              'assoc/comm axioms as the theory; owise equations as ordinary ones (Maude uses them '
              'in fewer cases); BOOL\'s if_then_else_fi, _==_ and _=/=_ by equations that give any '
              'of their possible values. Each only adds rewrites.')

STRATEGY_WHY = {
    'innermost': 'Every operator evaluates all its arguments before the top (Maude\'s default '
                 'strategy), so each of Maude\'s steps is an innermost step of the problem: its '
                 'innermost termination implies the termination of Maude\'s evaluation. BOOL\'s '
                 'equations that nothing reaches are left out.',
    'innermost+cs': 'Each strategy is a list of arguments followed by the top (as '
                    'if_then_else_fi\'s, strat (1 0)), so each of Maude\'s steps is an innermost '
                    'step of context-sensitive rewriting with the arguments of the strategies as '
                    'replacement map.',
    'cs': 'Maude only evaluates the arguments in the strategies (strat attributes; every '
          'argument when there is none): each of its steps is a step of context-sensitive '
          'rewriting with those arguments as replacement map.',
}


def wrap(text, indent='  '):
    import textwrap
    return textwrap.fill(text, 78, initial_indent=indent, subsequent_indent=indent)


def proof_document(res, route, problem, symbols, output):
    """A readable proof: what is proved, the route and why each step is
    sound, the names of the problem, the problem, and the tool's proof."""
    tool = TOOL_NAMES.get(res['by']['tool'], res['by']['tool'])
    strategy = route.get('strategy', 'full')
    under = {'innermost': ' under Maude\'s strategy (innermost)',
             'innermost+cs': ' under Maude\'s strategies (innermost context-sensitive)',
             'cs': ' under Maude\'s strategies (context-sensitive)'}.get(strategy, '')
    out = ['Termination proof by MTT 2.0',
           '',
           wrap('Claim: the %s of %s (%s) terminate%s.' % (res.get('checked', 'equations'), res['module'],
                                                          res['file'], under), ''),
           'Route %s, proved by %s.' % (route['route'], tool),
           '']
    steps = route.get('steps', [])
    out.append(wrap('1. From the module to a rewrite system. Each step preserves termination '
                    'downwards: if its result terminates, so does what it takes.', ''))
    k = 0
    for st in steps:
        k += 1
        out += ['', '  1.%d %s' % (k, st), wrap(STEP_WHY.get(st, ''), '      ')]
    k += 1
    out += ['', '  1.%d The TPDB problem' % k, wrap(WRITER_WHY, '      ')]
    if strategy != 'full':
        k += 1
        out += ['', '  1.%d The strategy' % k, wrap(STRATEGY_WHY[strategy], '      ')]
    out += ['', '2. The names of the problem (TPDB name: operator of the last module, arity).', '']
    out += ['  %-16s %s/%d' % (t, m, a) for t, m, a in symbols]
    out += ['', '3. The problem given to %s.' % tool, '']
    out += ['  ' + l if l else '' for l in problem.rstrip().splitlines()]
    out += ['', '4. The proof of %s that the problem terminates.' % tool, '']
    keep = [l for l in output.splitlines()
            if not l.startswith('Cannot find out cpu time') and not l.startswith('proof of /')]
    while keep and not keep[0].strip():
        keep.pop(0)
    out += ['  ' + l if l else '' for l in keep]
    out += ['', wrap('5. Conclusion: the problem terminates%s, so, by 1, the %s of %s terminate%s.'
            % ({'innermost': ' (innermost)', 'innermost+cs': ' (innermost, context-sensitive)',
                'cs': ' (context-sensitive)'}.get(strategy, ''), res.get('checked', 'equations'),
               res['module'], under), '')]
    return '\n'.join(out) + '\n'


def no_proof_document(res, route, problem, symbols, output):
    """A readable proof of non-termination: the claim, why the problem is
    the module itself (no_transfer's conditions), the names, the problem,
    and the tool's proof. With conditions, what is proved is operational
    non-termination: the evaluation of the conditions may not end, even if
    there is no infinite rewrite sequence."""
    tool = TOOL_NAMES.get(res['by']['tool'], res['by']['tool'])
    what = res.get('checked', 'equations')
    cond = route.get('conditional')
    claim = 'are not operationally terminating' if cond else 'do not terminate'
    pclaim = 'is not operationally terminating' if cond else 'does not terminate'
    out = ['%s proof by MTT 2.0' % ('Operational non-termination' if cond else 'Non-termination'),
           '',
           wrap('Claim: the %s of %s (%s) %s.' % (what, res['module'], res['file'], claim), ''),
           'Route %s, proved by %s.' % (route['route'], tool),
           '']
    out.append(wrap('1. The problem is the module itself.', ''))
    out += ['', wrap('NOSORTS changes nothing: the module has one sort, no memberships, no operator '
                     'declared at the kind, no special operator with arguments, no identities%s.'
                     % (' (RL2EQ makes the rules equations; there are no frozen arguments)'
                        if res.get('checked') == 'equations and rules' else ''), '      ')]
    out += ['', wrap('The TPDB problem adds no rewrites: there are no owise equations, the patterns '
                     'of the matching conditions have no defined operator, and an equality u = v, '
                     'written as u -> v when v has no defined operator and as a join u -> Z, v -> Z '
                     'otherwise, differs from Maude\'s (a common normal form) only when Z has no '
                     'normal form, and then the evaluation of the condition does not end either.',
                     '      ')]
    out += ['', '2. The names of the problem (TPDB name: operator of the module, arity).', '']
    out += ['  %-16s %s/%d' % (t, m, a) for t, m, a in symbols]
    out += ['', '3. The problem given to %s.' % tool, '']
    out += ['  ' + l if l else '' for l in problem.rstrip().splitlines()]
    out += ['', '4. The proof of %s that the problem %s.' % (tool, pclaim), '']
    keep = [l for l in output.splitlines()
            if not l.startswith('Cannot find out cpu time') and not l.startswith('proof of /')]
    while keep and not keep[0].strip():
        keep.pop(0)
    out += ['  ' + l if l else '' for l in keep]
    out += ['', wrap('5. Conclusion: the problem %s, so, by 1, the %s of %s %s.'
                     % (pclaim, what, res['module'], claim), '')]
    return '\n'.join(out) + '\n'


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------

def tools_for(info, tools):
    """The tools, of those asked for, that take a problem."""
    special = sum([info['conditional'], info['theory'], info['strategy'] != 'full'])
    out = []
    for t in tools:
        if t == 'aprove' and special <= 1:
            out.append(t)
        elif t == 'muterm' and not (info['theory'] and (info['conditional'] or info['strategy'] != 'full')):
            out.append(t)
        elif t == 'natt' and not info['conditional'] and info['strategy'] == 'full':
            out.append(t)                  # NaTT: plain and AC/C rewriting only
    return out


def kill_tool(p):
    """Stop a tool's run, a process group of its own: SIGTERM first, so that
    muterm-local.sh and natt-local.sh run their traps and kill their Docker
    containers (a SIGKILL would leave the container running until the tool's
    own time limit), then, 10 s later or once the leader has ended, SIGKILL
    to what is left of the group and its containers (release). Does not
    wait."""
    p.mtt_killed = True
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass

    def reap():
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        release(p, containers=True)
    threading.Thread(target=reap, daemon=True).start()


def tool_command(tool, file, timeout):
    if tool == 'aprove':
        return [mttenv.get('JAVA') or 'java', '-jar', mttenv.get('APROVE_JAR'), '-m', 'wst', '-p', 'plain',
                '-t', str(int(timeout)), file]
    if tool == 'muterm':
        return ['bash', MUTERM_LOCAL, file, str(int(timeout))]
    if tool == 'natt':
        return ['bash', NATT_LOCAL, file, str(int(timeout))]
    return None


def verdict(output):
    """The first line that is a verdict; AProVE may print notes before it,
    and KILLED when its own time limit is reached."""
    for l in output.splitlines():
        w = l.strip().split(' ')[0] if l.strip() else ''
        if w in ('YES', 'NO', 'MAYBE'):
            return w
        if l.strip() in ('KILLED', 'TIMEOUT'):       # AProVE's, muterm-local.sh's
            return 'TIMEOUT'
    return 'ERROR'


def _runnable(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


_IMAGES = {}


def _image_missing(image):
    """Why the Docker image cannot be used, or None. When the Docker engine
    does not answer, with Colima installed (stopped, say) the image is not
    looked for: the scripts start Colima themselves; without it (Linux,
    Docker Desktop) nothing starts the engine, and the tool cannot run."""
    if image not in _IMAGES:
        env = dict(os.environ)
        if which('colima'):
            env['DOCKER_CONTEXT'] = 'colima'
        try:
            p = subprocess.run([mttenv.get('DOCKER'), 'image', 'inspect', image], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=20)
            if p.returncode == 0:
                _IMAGES[image] = None
            elif 'No such image' in p.stderr or 'not found' in p.stderr.lower():
                _IMAGES[image] = 'no image %s' % image
            elif which('colima'):
                _IMAGES[image] = None              # the engine is not running: the scripts start Colima
            else:
                msg = (p.stderr.strip().splitlines() or ['no answer'])[-1]
                _IMAGES[image] = 'the Docker engine does not answer (%s)' % msg[:200]
        except (OSError, subprocess.TimeoutExpired) as e:
            _IMAGES[image] = (None if which('colima') else
                              'the Docker engine does not answer (%s)' % (str(e)[:200] or 'timeout'))
    return _IMAGES[image]


def which(name):
    import shutil
    return shutil.which(name)


def native(tool):
    """The binary of MU-TERM or NaTT installed here (MUTERM, NATT), run
    directly by muterm-local.sh and natt-local.sh; None: they use Docker."""
    b = mttenv.get(tool.upper())
    return b if _runnable(b) else None


def tool_where(tool):
    """How tool runs, for mtt.py --check."""
    if tool in ('muterm', 'natt'):
        b = native(tool)
        return b if b else 'in Docker, image %s' % mttenv.get(tool.upper() + '_IMAGE')
    return mttenv.get('APROVE_JAR')


def tool_missing(tool):
    """Why tool cannot run here, or None."""
    if tool == 'aprove':
        jar = mttenv.get('APROVE_JAR')
        if not jar or not os.path.isfile(jar):
            return 'AProVE: APROVE_JAR (environment or mtt.env) is not an aprove.jar: %s' % jar
        if not _runnable(mttenv.get('JAVA')):
            return 'AProVE: no java (set JAVA, or put java on the PATH)'
    elif tool in ('muterm', 'natt'):
        name, image, build = {'muterm': ('MU-TERM', 'MUTERM_IMAGE', 'docker pull it'),
                              'natt': ('NaTT', 'NATT_IMAGE', 'build it with backends/natt-docker/build.sh')}[tool]
        binary = native(tool)
        if binary:
            if tool == 'natt' and not which('z3'):
                return 'NaTT: %s, but no z3 on the PATH (NaTT calls it)' % binary
            return None
        if not _runnable(mttenv.get('DOCKER')):
            return ('%s: neither installed (set %s, or put it on the PATH) nor docker (set DOCKER, '
                    'or put docker on the PATH)' % (name, tool.upper()))
        why = _image_missing(mttenv.get(image))
        if why and why.startswith('no image'):
            return '%s: %s (%s, or set %s)' % (name, why, build, image)
        if why:
            return '%s: %s' % (name, why)
    else:
        return 'unknown tool %s' % tool
    return None


def tools_available():
    """The tools of TOOLS that can run here."""
    return [t for t in TOOLS if not tool_missing(t)]


# ---------------------------------------------------------------------------
# Running the routes
# ---------------------------------------------------------------------------

class Run:
    """The routes of a module, built and run in parallel."""

    def __init__(self, file, module, feats, rs, tools, timeout, jobs, keep_going, out_dir, log):
        self.file, self.module, self.feats, self.routes = file, module, feats, rs
        self.tools, self.timeout, self.keep_going, self.out_dir, self.log = tools, timeout, keep_going, out_dir, log
        self.built = {}                   # route name -> (problem, symbols)
        self.sem = threading.Semaphore(jobs)
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.live = set()                 # processes to stop: Popen and Maude
        self.problems = {}                # problem text -> route name
        self.res = {r.name: {'route': r.name, 'steps': r.steps(feats), 'answers': {}} for r in rs}
        self.winner = None
        self.noes = {}                    # (route, tool) -> the tool's output, for each NO
        self.route_procs, self.refuted = {}, set()
        self.work = tempfile.mkdtemp(prefix='mtt-')
        self.t0 = time.time()

    def _stop_all(self):
        with self.lock:
            live = list(self.live)
        for p in live:
            if isinstance(p, Maude):
                p.kill()
            elif p.poll() is None:
                kill_tool(p)

    def _route(self, route):
        """One route, in a thread: build its problem in a Maude session of its
        own, skip it if another route gave the same problem, and start a
        thread per tool that takes it."""
        r = self.res[route.name]
        t0 = time.time()
        sess = None
        try:
            sess = Maude()
            with self.lock:
                self.live.add(sess)
            if self.done.is_set():
                raise RuntimeError('stopped')
            timer = threading.Timer(self.timeout + 60, sess.kill)
            timer.start()
            try:
                sess.load(self.file)
                last = build(sess, self.module, route, self.feats)
                q = "upModule('%s, true)" % last
                drop = {tuple([k.rsplit('/', 1)[0], int(k.rsplit('/', 1)[1])]) for k in self.feats['bool_unused']} \
                    if route.strategy == 'innermost' else ()
                problem, info = tpdb(sess.string('tpdbOps(%s)' % q), sess.string('tpdbEqs(%s)' % q),
                                     route.strategy, drop)
            finally:
                timer.cancel()
        except Exception as e:                                        # noqa: BLE001
            r['status'] = 'stopped' if self.done.is_set() else 'error'
            r['error'] = str(e)[-800:]
            r['seconds'] = round(time.time() - t0, 2)
            self.log(r)
            return
        finally:
            if sess is not None:
                with self.lock:
                    self.live.discard(sess)
                sess.close()
        symbols = info.pop('symbols')
        r.update(info)
        r['transform_seconds'] = round(time.time() - t0, 2)
        with self.lock:
            same = self.problems.get(problem)
            if same is None:
                self.problems[problem] = route.name
        if not same:
            self.built[route.name] = (problem, symbols)
        if same:
            r['status'] = 'duplicate'
            r['same_as'] = same
            self.log(r)
            return
        path = pathlib.Path(self.work) / ('%s.trs' % re.sub(r'\W', '-', route.name))
        path.write_text(problem)
        r['problem_file'] = str(path)
        if self.out_dir:
            p = pathlib.Path(self.out_dir) / ('%s.%s.trs' % (self.module, route.name))
            p.write_text(problem)
            r['written'] = str(p)
        r['status'] = 'built'
        use = tools_for(info, self.tools)
        if not use:
            r['status'] = 'no tool'
            self.log(r)
            return
        threads = [threading.Thread(target=self._tool, args=(route, t, problem, str(path)), daemon=True)
                   for t in use]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def _tool(self, route, tool, problem, path):
        """One tool on one problem (at most --jobs at a time: self.sem); a YES
        may end the run (self.winner, _finish), a NO stops the other tools on
        the same problem."""
        r = self.res[route.name]
        a, out, t0 = 'STOPPED', '', time.time()
        with self.sem:
            if not self.done.is_set():
                t0 = time.time()
                try:
                    env = dict(os.environ)
                    if tool == 'aprove' and _runnable(mttenv.get('YICES2')):
                        env['PATH'] = YICES1_SHIM + os.pathsep + env.get('PATH', '')
                    if tool in ('muterm', 'natt'):
                        env.pop(tool.upper(), None)
                        if native(tool):
                            env[tool.upper()] = native(tool)
                    p = subprocess.Popen(tool_command(tool, path, self.timeout), stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                                         cwd=self.work, env=env, start_new_session=True)
                    register(p, tool)
                    with self.lock:
                        self.live.add(p)
                        self.route_procs.setdefault(route.name, set()).add(p)
                    try:
                        out, _ = p.communicate(timeout=self.timeout + 60)
                        a = verdict(out)
                    except subprocess.TimeoutExpired:
                        kill_tool(p)
                        out, a = '', 'TIMEOUT'
                    finally:
                        with self.lock:
                            self.live.discard(p)
                        if not getattr(p, 'mtt_killed', False):
                            # the leader has ended: what it left (AProVE's
                            # solvers) goes; kill_tool's reap does it otherwise
                            release(p)
                    if a != 'YES' and (self.done.is_set() or route.name in self.refuted):
                        a = 'STOPPED'
                except Exception as e:                            # noqa: BLE001
                    out, a = str(e), 'ERROR'
        entry = {'answer': a, 'seconds': round(time.time() - t0, 2)}
        stop = None
        with self.lock:
            r['answers'][tool] = entry
            if a == 'YES':
                # a proof of termination of rewriting is preferred to one
                # under Maude's strategy: after the latter, the others get
                # GRACE seconds more
                full = route.strategy == 'full'
                if self.winner is None or (full and self.winner[3] != 'full'
                                           and time.time() - self.winner[4] <= GRACE):
                    self.winner = (route.name, tool, out, route.strategy, time.time())
                    stop = 0 if full else GRACE
            if a == 'NO':
                self.noes[(route.name, tool)] = out
            if a == 'NO' and not self.keep_going:
                # the problem does not terminate: the other tools need not
                # go on with it
                self.refuted.add(route.name)
                others = [q for q in self.route_procs.get(route.name, ()) if q.poll() is None]
            else:
                others = []
        for q in others:
            kill_tool(q)
        self.log(dict(r, tool=tool, **entry))
        if stop is not None and not self.keep_going:
            if stop:
                threading.Timer(stop, self._finish).start()
            else:
                self._finish()

    def _finish(self):
        self.done.set()
        self._stop_all()

    def go(self):
        threads = [threading.Thread(target=self._route, args=(r,), daemon=True) for r in self.routes]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return self.res, self.winner, self.noes


def termination(file, module, rules=False, route_names=None, tools=TOOLS, timeout=60, jobs=6,
                keep_going=False, out_dir=None, log=None, announce=None):
    """The whole run on one module: its equations, and with rules=True its
    equations and rules. The result: answer (YES, NO, UNKNOWN, UNSUPPORTED,
    ERROR), by (route and tool), features, routes (each with its steps,
    problem summary and the tools' answers), excluded routes and why, and
    the proof (a text: see proof_document). log is called on each event (a
    route built or failed, a tool's answer), announce once the routes are
    chosen. keep_going: every route and tool to the end."""
    t0 = time.time()
    log = log or (lambda r: None)
    res = {'file': file, 'module': module, 'answer': 'UNKNOWN', 'by': None}
    big_stack()
    sess = Maude()
    try:
        res['file_warnings'] = sess.load(file)
        try:
            feats, scope, ops = analyse(sess, module, rules)
        except RuntimeError as e:
            res['answer'], res['error'] = 'ERROR', str(e)
            if res['file_warnings']:
                res['error'] += '; Maude said: ' + ' '.join(res['file_warnings'][:5])
            return res
    finally:
        sess.close()
    res['features'] = feats
    res['checked'] = 'equations and rules' if feats['rules'] else 'equations'
    if scope:
        res['answer'], res['unsupported'] = 'UNSUPPORTED', scope
        return res
    rs, why = routes(feats, ops)
    if route_names:
        rs = select(rs, route_names)
        why = {k: v for k, v in why.items() if k in route_names}
    res['excluded'] = why
    missing = {t: w for t in tools for w in [tool_missing(t)] if w}
    tools = [t for t in tools if t not in missing]
    if missing:
        res['tools_missing'] = missing
    res['tools'] = tools
    if not rs or not tools:
        res['error'] = 'no route' if not rs else 'no external tool available (see mtt.py --check)'
        res['answer'] = 'ERROR' if not tools else 'UNKNOWN'
        return res
    res['routes_planned'] = [{'route': r.name, 'steps': r.steps(feats)} for r in rs]
    if announce:
        announce(res)
    if out_dir:
        pathlib.Path(out_dir).mkdir(parents=True, exist_ok=True)
    run = Run(file, module, feats, rs, tools, timeout, jobs, keep_going, out_dir, log)
    try:
        results, winner, noes = run.go()
    finally:
        stop_groups()                  # the tools still being stopped, and their leftovers
    res['routes'] = list(results.values())
    if winner:
        route, tool, output, _, _ = winner
        res['answer'], res['by'] = 'YES', {'route': route, 'tool': tool}
        res['strategy'] = results[route].get('strategy', 'full')
        problem, symbols = run.built[route]
        res['proof'] = proof_document(res, results[route], problem, symbols, output)
    # a NO on the plain nosorts route is the module's when nothing in
    # feats['no_transfer'] stands in the way (see no_transfer)
    no = next(((r, t) for (r, t) in sorted(noes) if r == 'nosorts'), None)
    if no and not feats['no_transfer']:
        # a YES under Maude's strategy (a +innermost or +cs route) is about
        # another relation, and it stays the answer
        if not winner:
            res['answer'], res['by'] = 'NO', {'route': no[0], 'tool': no[1]}
            # with conditions, operational non-termination (see no_proof_document)
            res['operational'] = bool(results[no[0]].get('conditional'))
            problem, symbols = run.built[no[0]]
            res['proof'] = no_proof_document(res, results[no[0]], problem, symbols, noes[no])
    if res.get('proof') and out_dir:
        p = pathlib.Path(out_dir) / ('%s.proof.txt' % module)
        p.write_text(res['proof'])
        res['proof_written'] = str(p)
    res['seconds'] = round(time.time() - t0, 2)
    return res
