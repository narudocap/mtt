#!/usr/bin/env python3
"""External termination tools for a Maude functional module: the module is
taken, by termination-preserving module transformers, to what the tool
accepts, written in the (old) TPDB format, and given to the tool.

Usage (MAUDE_LIB is unset for Maude):
    python3 termination.py FILE MODULE [--tools aprove,muterm,muterm-web] [--timeout S]
                           [--keep DIR] [--innermost] [--json]

Pipeline (the MTT 2.0 report, repository mtt-docs, Section "From Maude modules to
termination tools"), each step only if needed:
    ID-REMOVE   identity attributes become equations
    MB2OS       memberships become membership predicates
    OS2U        sorts go into the names of the operators (no tool here has
                sorts); conditions are kept, and specialized
    UNRAVEL     (option all) conditional equations become unconditional ones,
                only when the module has assoc or comm axioms too (AProVE
                takes conditions or axioms, not both; otherwise the
                conditions go to the tool as conditions). After OS2U, not before: the fresh
                operators of UNRAVEL take their arguments at the kind level,
                and OS2U would specialize each of them for every sort of the
                kind, (sorts + 1)^arguments operators each
then the result, unsorted and unconditional, is written with its assoc and
comm axioms as (THEORY (AC f) (C g) (A h)), and the tool is called:
    aprove      APROVE_JAR (local; java; see mttenv.py)
    muterm      MUTERM_IMAGE (local, in a container: muterm-local.sh)
    muterm-web  MU-TERM's web interface (http://zenon.dsic.upv.es/muterm/):
                this SENDS THE PROBLEM TO AN EXTERNAL SERVER; only on request.
The answer is the tool's YES (the module terminates: every step of the
pipeline preserves termination downwards), NO (the transformed system does
not terminate, which says nothing about the module: the transformations add
rewrites) or MAYBE. owise equations and built-in operators with arguments are
rejected (no termination-preserving transformation); evaluation strategies are
ignored (termination of rewriting implies termination under any strategy).
With --innermost, the problem says (STRATEGY INNERMOST), as Maude evaluates
equations, when that is sound (innermost_ok: OS2U the only step, no subsorts,
no strat attribute in the equations), for MU-TERM (not with a THEORY) and for
AProVE on plain TRSs (it refuses innermost with conditions or axioms); the
answer then says which tools got it ('innermost').
"""
import os, re, sys, json, time, signal, pathlib, subprocess, tempfile, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
MT = HERE.parent
sys.path.insert(0, str(MT / 'poly'))
sys.path.insert(0, str(MT))
import mttenv                                       # APROVE_JAR, JAVA, YICES2
from mttload import loadable                        # the user's file, without its quit
import poly                                         # ExpMaude, sexprs, term

APROVE = mttenv.get('APROVE_JAR')                   # checked with release master_2026_02_15
MUTERM_URL = 'http://zenon.dsic.upv.es/muterm/filter.php'


def module_steps(exp, M):
    """The module expressions of the pipeline, from the module M."""
    q = "upModule('%s, true)" % M
    has = lambda term: exp.red(term) in ('true', '(true).Bool')
    steps = []
    if has('hasIds(getOps(%s))' % q):
        steps.append('ID-REMOVE[%s]')
    if has('getMbs(%s) =/= none' % q):
        steps.append('MB2OS[%s]')
    steps.append('OS2U[%s]')
    return steps


def transform(exp, M):
    """Apply the pipeline; the name of the last module and the steps."""
    exp.module = 'TERMINATION-DRIVER'
    cur, done = M, []
    for k, step in enumerate(module_steps(exp, M)):
        name = '%s-T%d' % (M, k)
        out = exp.run('make %s is %s endm' % (name, step % cur))
        if 'Warning' in out:
            raise RuntimeError('%s failed:\n%s' % (step % cur, out[-1500:]))
        cur = name
        done.append(step.split('[')[0])
    # conditions: kept, as conditional rules, unless there are axioms too
    # (AProVE takes one or the other); then unraveled
    q = "upModule('%s, true)" % cur
    conditional = exp.red("tpdbEqs(%s)" % q).count('(crule') > 0
    if conditional and exp.red('tpdbAxioms(%s)' % q) in ('true', '(true).Bool'):
        name = '%s-T%d' % (M, len(done))
        out = exp.run('make %s is UNRAVEL[%s](all) endm' % (name, cur))
        if 'Warning' in out:
            raise RuntimeError('UNRAVEL failed:\n' + out[-1500:])
        cur = name
        done.append('UNRAVEL')
    return cur, done


# ---------------------------------------------------------------------------
# The TPDB format
# ---------------------------------------------------------------------------

class Names:
    """Names of the TPDB file: letters, digits, and the original kept when
    it is already one; otherwise f1, f2, ... (x1, ... for variables)."""
    def __init__(self, prefix):
        self.prefix, self.map, self.used = prefix, {}, set()

    def __call__(self, name):
        if name not in self.map:
            base = name if re.fullmatch(r'[A-Za-z][A-Za-z0-9]*', name) else None
            if base is None or base in self.used:
                base = '%s%d' % (self.prefix, len(self.map) + 1)
                while base in self.used:
                    base += 'x'
            self.map[name] = base
            self.used.add(base)
        return self.map[name]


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


def tpdb(exp, mod):
    """The TPDB problem of the (unsorted) module mod: unconditional, with its
    assoc and comm axioms as a THEORY, or conditional (CONDITIONTYPE
    ORIENTED), without axioms. A matching condition U := V is the oriented
    condition V -> U; an equality U = V, both sides evaluated to the same
    normal form, is U -> V when V has no defined symbol (V -> U when U has
    none), as in the oriented CTRSs of the TPDB, and U -> Z, V -> Z, with Z
    fresh, otherwise."""
    q = "upModule('%s, true)" % mod
    ops, theory = {}, []
    fn, vn = Names('f'), Names('x')
    for tree in sexprs(exp.string('polyOps(%s)' % q)):
        _, name, arity, *flags = tree
        ops[(name, int(arity))] = flags
        if 'a' in flags and 'c' in flags:
            theory.append('(AC %s)' % fn(name))
        elif 'c' in flags:
            theory.append('(C %s)' % fn(name))
        elif 'a' in flags:
            theory.append('(A %s)' % fn(name))
    variables = set()

    def show(t):
        if isinstance(t, str):                     # ?X:S, a variable
            v = vn(t[1:].split(':')[0])
            variables.add(v)
            return v
        f, args = fn(t[0]), t[1:]
        if not args:
            return f
        if len(args) > 2 and ops.get((t[0], 2)) and 'a' in ops[(t[0], 2)]:
            r = show(args[0])                      # flattened assoc: binary
            for x in args[1:]:
                r = '%s(%s,%s)' % (f, r, show(x))
            return r
        return '%s(%s)' % (f, ','.join(show(x) for x in args))

    rules, conditional, fresh = [], False, [0]
    eqs = sexprs(exp.string('tpdbEqs(%s)' % q))
    # defined symbols: the roots of the left-hand sides
    defined = {(e[1][0], len(e[1]) - 1) for e in eqs if not isinstance(e[1], str)}

    def irreducible(t):
        """No defined symbol in t: every instance by normal forms (Maude
        binds variables to normal forms) is a normal form."""
        return isinstance(t, str) or ((t[0], len(t) - 1) not in defined
                                      and all(irreducible(x) for x in t[1:]))

    def cond(c):
        kind, u, v = c
        if kind == 'match':
            return ['%s -> %s' % (show(v), show(u))]
        # u = v: u and v have the same normal form. When one side is
        # irreducible, the other reaches it: an oriented condition, exactly
        # (u -> v as in the oriented CTRSs of the TPDB, e.g. C = true).
        if irreducible(v):
            return ['%s -> %s' % (show(u), show(v))]
        if irreducible(u):
            return ['%s -> %s' % (show(v), show(u))]
        # otherwise a join through a fresh variable
        fresh[0] += 1
        z = vn('Z_%d' % fresh[0])
        variables.add(z)
        return ['%s -> %s' % (show(u), z), '%s -> %s' % (show(v), z)]

    for tree in eqs:
        kind, l, r, *cs = tree
        line = '  %s -> %s' % (show(l), show(r))
        if cs:
            conditional = True
            line += ' | ' + ', '.join(x for c in cs for x in cond(c))
        rules.append(line)
    if conditional and theory:
        raise RuntimeError('conditions and axioms together (UNRAVEL should have removed the conditions)')
    out = '(CONDITIONTYPE ORIENTED)\n' if conditional else ''
    out += '(VAR %s)\n' % ' '.join(sorted(variables))
    if theory:
        out += '(THEORY %s)\n' % ' '.join(theory)
    out += '(RULES\n%s\n)\n' % '\n'.join(rules)
    return out, fn.map


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------

MUTERM_LOCAL = str(HERE / 'muterm-local.sh')    # MU-TERM in a container (Colima)
# AProVE calls Yices 1 (`yices -e FILE`, Yices 1's language); this folder has
# a `yices` that translates for Yices 2 (YICES2), put first on AProVE's PATH only.
YICES1_SHIM = str(HERE / 'yices1-shim')


def tool_command(tool, file, timeout):
    """The command that runs a tool on a TPDB file, or None for the web."""
    if tool == 'aprove':
        return [mttenv.get('JAVA') or 'java', '-jar', APROVE, '-m', 'wst', '-p', 'plain', '-t', str(int(timeout)), file]
    if tool == 'muterm':
        return ['bash', MUTERM_LOCAL, file, str(int(timeout))]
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


def muterm_web(problem, timeout):
    data = urllib.parse.urlencode({'TRSCad': problem, 'solver': '0', 'maxvalue': '4',
                                   'timeouti': str(int(timeout)), 'polytype': '0',
                                   'coeffstype': '0', 'coeffsdim': '1'}).encode()
    req = urllib.request.Request(MUTERM_URL, data=data,
                                 headers={'Content-Type': 'application/x-www-form-urlencoded'})
    with urllib.request.urlopen(req, timeout=timeout + 60) as r:
        html = r.read().decode('utf-8', 'replace')
    text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()
    return verdict(text), text


def run_tools(problem, tools, timeout):
    """Run the tools in parallel on the problem (a string, or a string per
    tool); the first definite answer
    (YES or NO) wins, and the others are stopped; otherwise the answers of
    all. Returns (answer, tool, output, {tool: answer})."""
    import threading
    d = tempfile.mkdtemp(prefix='termination-')
    problems = problem if isinstance(problem, dict) else {t: problem for t in tools}
    files = {}
    for tool in tools:                           # a problem per tool (--innermost)
        files[tool] = str(pathlib.Path(d) / ('%s.trs' % tool))
        pathlib.Path(files[tool]).write_text(problems[tool])
    procs, answers, outputs = {}, {}, {}
    done = threading.Event()
    lock = threading.Lock()

    def one(tool):
        try:
            if tool == 'muterm-web':
                a, out = muterm_web(problems[tool], timeout)
            else:
                env = dict(os.environ)
                if tool == 'aprove':
                    env['PATH'] = YICES1_SHIM + os.pathsep + env.get('PATH', '')
                p = subprocess.Popen(tool_command(tool, files[tool], timeout), stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, cwd=d, env=env,
                                     start_new_session=True)
                with lock:
                    procs[tool] = p
                try:
                    out, _ = p.communicate(timeout=timeout + 60)
                    a = verdict(out)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    out, a = '', 'TIMEOUT'
        except Exception as e:
            out, a = str(e), 'ERROR'
        with lock:
            if not done.is_set():
                answers[tool], outputs[tool] = a, out
                if a in ('YES', 'NO'):
                    done.set()

    threads = [threading.Thread(target=one, args=(t,), daemon=True) for t in tools]
    for t in threads:
        t.start()
    while not done.is_set() and any(t.is_alive() for t in threads):
        done.wait(0.2)
    with lock:
        for tool, p in procs.items():            # stop the others
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    for tool in tools:
        answers.setdefault(tool, 'STOPPED')
    for a in ('YES', 'NO', 'MAYBE', 'TIMEOUT', 'ERROR'):
        for tool in tools:
            if answers[tool] == a:
                return a, tool, outputs.get(tool, ''), answers
    return 'STOPPED', None, '', answers


def big_stack():
    """The largest stack allowed, for the Maude session (inherited): the
    transformed modules are large, and Maude's metalevel recursion deep."""
    import resource
    soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
    try:
        resource.setrlimit(resource.RLIMIT_STACK, (hard, hard))
    except (ValueError, OSError):
        pass


def innermost_ok(exp, module, steps):
    """Whether innermost termination of the TPDB problem implies termination
    of the equations of module, or why not. Maude evaluates equations
    innermost (arguments first) unless a strat attribute says otherwise;
    that only carries over when the pipeline did nothing but rename: OS2U
    alone, without subsorts (then it is a bijection on terms, with no
    coercions). Not shown for ID-REMOVE, MB2OS, OS2U's coercions or UNRAVEL."""
    if steps != ['OS2U']:
        return 'pipeline steps %s' % ' '.join(steps)
    q = "upModule('%s, true)" % module
    if exp.red('getSubsorts(%s) == none' % q) not in ('true', '(true).Bool'):
        return 'subsorts (OS2U adds coercions)'
    strat = set(exp.string('tpdbStratOps(%s)' % q).split())
    used = set(re.findall(r'\( (\S+)', exp.string('tpdbEqs(%s)' % q)))   # ( F ...
    if strat & used:
        return 'strat attributes: %s' % ' '.join(sorted(strat & used))
    return None


def with_innermost(problem):
    """The problem with (STRATEGY INNERMOST), after its VAR declaration."""
    return re.sub(r'(\(VAR [^)]*\)\n)', r'\1(STRATEGY INNERMOST)\n', problem, count=1)


def tool_missing(tool):
    """Why tool cannot run here, or None."""
    if tool == 'aprove':
        if not APROVE or not os.path.isfile(APROVE):
            return 'AProVE: APROVE_JAR (environment or mtt.env) is not an aprove.jar: %s' % APROVE
        if not mttenv.get('JAVA'):
            return 'AProVE: no java (set JAVA, or put java on the PATH)'
        if not mttenv.get('YICES2'):
            return 'AProVE: no Yices 2 for the Yices 1 shim (set YICES2, or put yices on the PATH)'
    elif tool == 'muterm':
        if not mttenv.get('DOCKER'):
            return 'MU-TERM: no docker (set DOCKER, or put docker on the PATH)'
    elif tool != 'muterm-web':
        return 'unknown tool %s' % tool
    return None


def termination(file, module, tools=('aprove',), timeout=60, keep=None, innermost=False):
    t0 = time.time()
    missing = [w for w in map(tool_missing, tools) if w]
    if missing:
        return {'module': module, 'tools': list(tools), 'answer': 'ERROR', 'error': '; '.join(missing)}
    big_stack()
    exp = poly.ExpMaude()
    try:
        exp.run('load %s\nload %s\nload %s\nload %s\nload %s' % (
            HERE / 'tpdb.maude', MT / 'id-remove.maude', MT / 'mb2os.maude',
            MT / 'os2u.maude', loadable(file)))
        exp.run('fmod TERMINATION-DRIVER is pr TPDB-OUT . pr OS2U . pr MB2OS-CORE . endfm')
        res = {'module': module, 'tools': list(tools)}
        last, res['steps'] = transform(exp, module)
        exp.module = 'TERMINATION-DRIVER'
        if exp.red("rpoSupported(upModule('%s, true))" % last) not in ('true', '(true).Bool'):
            res['unsupported'] = exp.red("rpoUnsupportedMsg(upModule('%s, true))" % last)[:800]
            res['answer'] = 'UNSUPPORTED'
            return res
        problem, names = tpdb(exp, last)
        res['rules'] = problem.count(' -> ') - problem.count(' | ') * 0
        res['conditional'] = problem.startswith('(CONDITIONTYPE')
        problems = {t: problem for t in tools}
        if innermost:
            why = innermost_ok(exp, module, res['steps'])
            if why:
                res['innermost'] = 'not used: ' + why
            else:
                # MU-TERM: innermost with conditions too, but not with a THEORY
                # (it drops conditions there; innermost modulo axioms untested).
                # AProVE: innermost only for plain TRSs.
                plain = not res['conditional'] and '(THEORY' not in problem
                res['innermost'] = []
                for t in tools:
                    if (t.startswith('muterm') and '(THEORY' not in problem) or (t == 'aprove' and plain):
                        problems[t] = with_innermost(problem)
                        res['innermost'].append(t)
        if keep:
            pathlib.Path(keep).mkdir(parents=True, exist_ok=True)
            for t in tools:
                (pathlib.Path(keep) / ('%s.%s.trs' % (module, t))).write_text(problems[t])
        answer, by, proof, answers = run_tools(problems, list(tools), timeout)
        res['answer'], res['by'], res['answers'], res['proof'] = answer, by, answers, proof[:20000]
        res['seconds'] = round(time.time() - t0, 2)
        return res
    finally:
        exp.close()


def main():
    import argparse
    ap = argparse.ArgumentParser(description='External termination tools for a Maude module')
    ap.add_argument('file')
    ap.add_argument('module')
    ap.add_argument('--tools', default='aprove',
                    help='comma-separated, run in parallel: aprove, muterm (local, Colima), muterm-web')
    ap.add_argument('--timeout', type=float, default=60)
    ap.add_argument('--keep', help='folder where the TPDB problem is written')
    ap.add_argument('--innermost', action='store_true',
                    help='innermost rewriting (STRATEGY INNERMOST) where it is sound: see innermost_ok')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    res = termination(str(pathlib.Path(a.file).resolve()), a.module, a.tools.split(','), a.timeout, a.keep,
                      a.innermost)
    if a.json:
        print(json.dumps(res))
    else:
        for k, v in res.items():
            if k != 'proof':
                print('%s: %s' % (k, v))
        if res.get('proof'):
            print('proof:\n' + res['proof'][:3000])


if __name__ == '__main__':
    main()
