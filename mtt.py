#!/usr/bin/env python3
"""MTT 2.0: does the equational part of a Maude module terminate?

Usage:
    python3 mtt.py FILE MODULE [--methods rpo,poly,poly-rpo,external]
                   [--timeout S] [--tools aprove,muterm] [--innermost]
                   [--all] [--out DIR] [--json] [--verbose]
    python3 mtt.py --check

The single entry point to the tools of MTT. It follows the chain of the
documentation (docs/getting-started.md, "The workflow"), each step only if
the previous ones did not prove the module:

  0. analysis   the module exists; it is in scope (no owise equations, no
                built-in operators with arguments, no variable left sides);
                its features, which decide the steps below: memberships,
                identity attributes, conditional equations, assoc/comm axioms
  1. rpo        RPO[M] (rpo.maude): a recursive path ordering; it applies
                MB2OS (memberships), UNRAVEL (matching conditions) and
                ID-REMOVE (identities) itself, when needed
  2. poly       poly.py --mode poly: a linear polynomial interpretation;
                on MB2OS[M] when M has memberships
  3. poly-rpo   poly.py --mode poly-rpo: interpretations remove equations,
                RPO proves the rest; on MB2OS[M] too
  4. external   backends/termination.py: ID-REMOVE, MB2OS, OS2U and, with
                conditions and axioms together, UNRAVEL(all); then AProVE
                and MU-TERM in parallel, the first YES or NO wins

Every step runs in its own process, with a time limit (--timeout, per
step). The answer is YES (some step proved that the equations terminate;
"by" says which), UNKNOWN (none did), UNSUPPORTED (out of scope) or ERROR.
The exit status is 0, 1, 2 and 3 for them.

--out DIR keeps the proofs: the module with its RPO (MODULE.rpo.maude), the
interpretations (MODULE.poly.json, MODULE.poly-rpo.json), the external
tool's proof and the TPDB problems (MODULE.external.txt, MODULE.*.trs).

Where the programs are (Maude, Python with maude-se, AProVE, Yices 2,
docker): mttenv.py; --check says what is found.
"""
import argparse
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import textwrap
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import mttenv                                         # noqa: E402

METHODS = ['rpo', 'poly', 'poly-rpo', 'external']
EXIT = {'YES': 0, 'UNKNOWN': 1, 'UNSUPPORTED': 2, 'ERROR': 3}


# ---------------------------------------------------------------------------
# Processes
# ---------------------------------------------------------------------------

def run(cmd, timeout, cwd=None, env=None):
    """Run cmd; (exit code, output with stderr, timed out)."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, cwd=cwd, env=env, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = p.communicate()
        return None, out or '', True


def maude_batch(text, timeout, advise=False):
    """Run Maude (MAUDE, without MAUDE_LIB) on text, a file of commands."""
    with tempfile.TemporaryDirectory(prefix='mtt-') as d:
        f = pathlib.Path(d) / 'mtt-run.maude'
        f.write_text(text + '\nquit\n')
        cmd = [mttenv.maude(), '-no-banner', '-no-tecla'] + ([] if advise else ['-no-advise']) + [str(f)]
        return run(cmd, timeout, cwd=str(ROOT))


def big_stack():
    """The largest stack allowed, inherited by Maude: the metalevel
    recursion on large modules is deep."""
    import resource
    _, hard = resource.getrlimit(resource.RLIMIT_STACK)
    try:
        resource.setrlimit(resource.RLIMIT_STACK, (hard, hard))
    except (ValueError, OSError):
        pass


def marker(name):
    return "red in QID : 'MTT-%s ." % name


def after(out, name):
    """The output after the reduction of marker name (what the commands
    after it printed), or None if Maude did not get there."""
    m = re.search(r"^result Qid: 'MTT-%s\n" % re.escape(name), out, re.M)
    return out[m.end():] if m else None


def results(out):
    """The results of the reductions in out, in order (continuation lines
    joined)."""
    res = []
    for m in re.finditer(r'^result [^:\n]*: (.*(?:\n {4}.*)*)', out, re.M):
        res.append(re.sub(r'\n\s+', ' ', m.group(1)).strip())
    return res


def maude_strings(text):
    return [s.replace('\\"', '"') for s in re.findall(r'"((?:[^"\\]|\\.)*)"', text)]


def last_json(out):
    for line in reversed(out.strip().splitlines()):
        line = line.strip()
        if line.startswith('{'):
            try:
                return json.loads(line)
            except ValueError:
                pass
    return None


def tail(out, n=1500):
    return out[-n:].strip()


def stage(name, status, summary, t0, **details):
    return {'stage': name, 'status': status, 'summary': summary,
            'seconds': round(time.time() - t0, 2), 'details': details}


# ---------------------------------------------------------------------------
# 0. Analysis
# ---------------------------------------------------------------------------

def prepare(file, work):
    """A copy of file that the steps can load and then go on: without
    quit commands, and with the paths of its load commands absolute (they
    are relative to the folder of file)."""
    base = pathlib.Path(file).parent
    lines = []
    for line in pathlib.Path(file).read_text().splitlines():
        if re.fullmatch(r'\s*(quit|q)\s*\.?\s*', line):
            continue
        m = re.match(r'(\s*)(s?load)\s+(\S+)(.*)$', line)
        if m and not m.group(3).startswith(('/', '~')):
            line = '%s%s %s%s' % (m.group(1), m.group(2), (base / m.group(3)).resolve(), m.group(4))
        lines.append(line)
    out = pathlib.Path(work) / ('mtt-' + pathlib.Path(file).name)
    out.write_text('\n'.join(lines) + '\n')
    return str(out)


CHECK_MODULE = """
fmod MTT-CHECK is
  pr TPDB-OUT .
  pr OS2U .
  var E : Equation .
  var Es : EquationSet .
  var Mb : MembAx .
  var Mbs : MembAxSet .
  op mttEqs : EquationSet -> Nat .
  eq mttEqs(none) = 0 .
  eq mttEqs(E Es) = s mttEqs(Es) .
  op mttCeqs : EquationSet -> Nat .
  eq mttCeqs(none) = 0 .
  eq mttCeqs((ceq T:Term = T':Term if C:Condition [A:AttrSet] .) Es) = s mttCeqs(Es) .
  eq mttCeqs(E Es) = mttCeqs(Es) [owise] .
  op mttMbs : MembAxSet -> Nat .
  eq mttMbs(none) = 0 .
  eq mttMbs(Mb Mbs) = s mttMbs(Mbs) .
endfm
"""


def analyse(file, module, timeout):
    """Whether the module exists, is in scope, and its features."""
    q = "upModule('%s, true)" % module
    eqs = 'removeNonExec(getEqs(%s))' % q
    terms = [
        "upModule('%s, false) :: Module" % module,
        'mttEqs(%s)' % eqs,
        'mttCeqs(%s)' % eqs,
        'mttMbs(getMbs(%s))' % q,
        'hasIds(getOps(%s))' % q,
        'tpdbAxioms(%s)' % q,
        # the scope: RPO's messages, but for memberships (MB2OS removes them)
        'rpoVarLhsMsg(%s, rpoVarLhsEqs(%s)) rpoOwiseMsg(%s, rpoOwiseEqs(%s)) '
        'rpoSpecialMsg(rpoSpecialNames(getOps(%s), none))' % (q, eqs, q, eqs, q),
    ]
    text = '\n'.join([
        'load %s' % (ROOT / 'backends' / 'tpdb.maude'),
        'load %s' % (ROOT / 'os2u.maude'),
        marker('LOADED'),
        'load %s' % file,
        marker('FILE'),
        CHECK_MODULE,
        "red in MTT-CHECK : upModule('%s, false) :: Module ." % module,
    ])
    code, out, timed_out = maude_batch(text, timeout)
    if timed_out:
        raise RuntimeError('Maude did not load the module in %s s' % timeout)
    loaded = after(out, 'LOADED')
    if loaded is None:
        raise RuntimeError('Maude could not load MTT (is MAUDE a Maude with module transformers, '
                           'and MAUDE_LIB unset?):\n' + tail(out))
    fileout = loaded[:loaded.find("result Qid: 'MTT-FILE")] if "'MTT-FILE" in loaded else loaded
    file_warnings = [b.split('\n')[0] for b in message_blocks(fileout, 'Warning')]
    r = results(after(out, 'FILE') or '')
    if not r or r[-1] != 'true':
        raise RuntimeError('no module %s in the file%s' % (
            module, ('; Maude said:\n' + '\n'.join(file_warnings[:10])) if file_warnings else ''))
    # the module is there: now the features
    text2 = text + '\n' + '\n'.join('red in MTT-CHECK : %s .' % t for t in terms[1:])
    code, out, timed_out = maude_batch(text2, timeout)
    r = results(after(out, 'FILE') or '')[1:]
    if timed_out or len(r) != len(terms) - 1:
        raise RuntimeError('the analysis of %s failed:\n%s' % (module, tail(out)))
    nat = lambda s: int(re.sub(r'\D', '', s) or 0)
    feats = {
        'equations': nat(r[0]),
        'conditional': nat(r[1]),
        'memberships': nat(r[2]),
        'identities': r[3] == 'true',
        'axioms': r[4] == 'true',
    }
    scope = [] if r[5].endswith('nil') or r[5] == '(nil).SystemMsgList' else \
        [re.sub(r'^RPO: no order given: RPO does not handle', 'MTT does not handle', x) for x in maude_strings(r[5])]
    return feats, scope, file_warnings


def describe(feats):
    f = feats
    parts = ['%d equation%s' % (f['equations'], '' if f['equations'] == 1 else 's')]
    if f['conditional']:
        parts[0] += ' (%d conditional)' % f['conditional']
    parts.append('%d membership%s' % (f['memberships'], '' if f['memberships'] == 1 else 's')
                 if f['memberships'] else 'no memberships')
    parts.append('identity attributes' if f['identities'] else 'no identities')
    parts.append('assoc/comm axioms' if f['axioms'] else 'no assoc/comm')
    return ', '.join(parts)


def external_route(feats):
    """The steps of termination.py for these features (the diagram)."""
    steps = (['ID-REMOVE'] if feats['identities'] else []) + \
            (['MB2OS'] if feats['memberships'] else []) + ['OS2U']
    if feats['conditional'] or feats['memberships']:
        # MB2OS turns memberships into conditional equations
        steps.append('UNRAVEL(all)' if feats['axioms'] else 'oriented CTRS')
    return steps


# ---------------------------------------------------------------------------
# 1. RPO
# ---------------------------------------------------------------------------

def result_name(module, suffix):
    return '%s-%s' % (module, suffix) if re.fullmatch(r'[A-Za-z0-9_-]+', module) else 'MTT-%s-RESULT' % suffix


def message_blocks(text, kind):
    """The messages of kind (Warning, Advisory) in text, each with the
    Advisory lines that follow it (the equations it names)."""
    blocks, cur = [], None
    for line in text.splitlines():
        # without Maude's location of the command ("mtt-run.maude", line 4 (make ...): )
        line = re.sub(r'^(Warning|Advisory): "[^"]*", line \d+ \([^)]*\): ', r'\1: ', line)
        if line.startswith(kind + ':') and not line.startswith('Advisory:   '):
            cur = [line]
            blocks.append(cur)
        elif cur is not None and line.startswith('Advisory:   '):
            cur.append('  ' + line[len('Advisory:'):].strip())
        elif cur is not None and line.startswith('    '):          # Maude's line breaks
            cur[-1] += ('' if cur[-1].endswith('(') else ' ') + line.strip()
        else:
            cur = None
    return ['\n'.join(b) for b in blocks]


def step_rpo(file, module, feats, timeout, out_dir):
    t0 = time.time()
    name = result_name(module, 'RPO')
    text = '\n'.join([
        'load %s' % (ROOT / 'rpo.maude'),
        'load %s' % file,
        marker('RPO'),
        'make %s is RPO[%s] endm' % (name, module),
        marker('SHOW'),
        'show all %s .' % name,
    ])
    code, out, timed_out = maude_batch(text, timeout, advise=True)
    if timed_out:
        return stage('rpo', 'timeout', 'no answer in %s s' % timeout, t0)
    made = after(out, 'RPO')
    if made is None:
        return stage('rpo', 'error', 'Maude failed', t0, output=tail(out))
    made_text = made[:made.find("result Qid: 'MTT-SHOW")] if "'MTT-SHOW" in made else made
    shown = after(out, 'SHOW') or ''
    warnings = [b for b in message_blocks(made_text, 'Warning') if re.search(r'\bRPO: ', b)]
    advisories = [b for b in message_blocks(made_text, 'Advisory') if re.search(r'\bRPO: ', b)]
    m = re.search(r'^(fmod|fth|mod|th) .*?^end(fm|th|m)\b', shown, re.M | re.S)
    applied = [s for s, key in (('ID-REMOVE', 'identities were removed'), ('MB2OS', 'memberships were replaced'),
                                ('UNRAVEL', 'unraveled')) if any(key in a for a in advisories)]
    details = {'applied': applied, 'warnings': warnings, 'advisories': advisories}
    if warnings or not m:
        why = 'no order: every order contradicts some equation'
        if not m and not warnings:
            why = 'no result'
            details['output'] = tail(out)
        return stage('rpo', 'not-proved', why, t0, **details)
    unproved = [a for a in advisories if 'does not prove' in a]
    if out_dir:
        path = pathlib.Path(out_dir) / ('%s.rpo.maude' % module)
        path.write_text(m.group(0) + '\n')
        details['written'] = str(path)
    details['module'] = m.group(0)
    if unproved:
        n = sum(a.count('\nAdvisory:   ') for a in unproved)
        return stage('rpo', 'partial', 'an order, but %s equation%s not proved' % (n or 'some', '' if n == 1 else 's'),
                     t0, **details)
    return stage('rpo', 'proved', 'every equation decreases in the RPO written into %s' % name, t0, **details)


# ---------------------------------------------------------------------------
# 2, 3. POLY, POLY+RPO
# ---------------------------------------------------------------------------

def python_with_maude_se():
    """The Python for poly.py, or the reason why there is none."""
    py = mttenv.get('MTT_PYTHON')
    if not py:
        return None, 'no Python with maude-se: set MTT_PYTHON, or create poly/.venv (see the installation)'
    code, out, timed_out = run([py, '-c', 'import maudeSE, z3'], 60)
    if code != 0:
        return None, '%s cannot import maudeSE and z3: pip install maude-se' % py
    return py, None


def poly_input(mode, file, module, feats, work):
    """The file, module and module expression poly.py gets: MB2OS[M] when M
    has memberships (poly.py only takes order-sorted modules); for
    poly-rpo, ID-REMOVE[M] (then MB2OS) when M has identities, as RPO[M]
    does: the RPO of poly-rpo (rpoSearch) does not remove them itself, and
    would judge M without the variants that Maude rewrites with."""
    steps = (['ID-REMOVE'] if mode == 'poly-rpo' and feats['identities'] else []) + \
            (['MB2OS'] if feats['memberships'] else [])
    if not steps:
        return file, module, module
    lines = ['load %s' % (ROOT / 'id-remove.maude'), 'load %s' % (ROOT / 'mb2os.maude'), 'load %s' % file]
    cur, expr = module, module
    for k, step in enumerate(steps):
        name = result_name(module, 'MTT%d' % k)
        lines.append('make %s is %s[%s] endm' % (name, step, cur))
        cur, expr = name, '%s[%s]' % (step, expr)
    f = pathlib.Path(work) / ('mtt-%s-input.maude' % mode)
    f.write_text('\n'.join(lines) + '\n')
    return str(f), cur, expr


def step_poly(mode, file, module, feats, timeout, out_dir, work, python, call_timeout):
    t0 = time.time()
    pfile, pmod, expr = poly_input(mode, file, module, feats, work)
    cmd = [python, str(ROOT / 'poly' / 'poly.py'), pfile, pmod, '--mode', mode, '--json',
           '--timeout', str(call_timeout)]
    code, out, timed_out = run(cmd, timeout, cwd=str(ROOT / 'poly'))
    details = {'input': expr}
    if timed_out:
        return stage(mode, 'timeout', 'no answer in %s s' % timeout, t0, **details)
    res = last_json(out)
    if res is None:
        return stage(mode, 'error', 'poly.py failed', t0, output=tail(out), **details)
    details['result'] = res
    if 'unsupported' in res:
        return stage(mode, 'not-applicable', ' '.join(maude_strings(res['unsupported'])) or res['unsupported'],
                     t0, **details)
    if out_dir:
        path = pathlib.Path(out_dir) / ('%s.%s.json' % (module, mode))
        path.write_text(json.dumps(res, indent=1) + '\n')
        details['written'] = str(path)
    eqs, unproved = res.get('eqs', 0), res.get('unproved', 0)
    if mode == 'poly':
        if unproved == 0 and res.get('interpretation'):
            return stage(mode, 'proved', 'a linear interpretation over the naturals >= %s proves every equation'
                         % res.get('min'), t0, **details)
        if res.get('interpretation'):
            return stage(mode, 'partial', '%d of %d equations proved' % (eqs - unproved, eqs), t0, **details)
        return stage(mode, 'not-proved', 'no interpretation found', t0, **details)
    removed = sum(len(r) for r in res.get('removed', []))
    if unproved == 0:
        rounds = len(res.get('removed', []))
        return stage(mode, 'proved', '%d equation%s removed by interpretations (%d round%s), RPO proves the other %d'
                     % (removed, '' if removed == 1 else 's', rounds, '' if rounds == 1 else 's', res.get('left', 0)),
                     t0, **details)
    return stage(mode, 'not-proved', '%d removed by interpretations; RPO does not prove %d of the other %d'
                 % (removed, unproved, res.get('left', 0)), t0, **details)


# ---------------------------------------------------------------------------
# 4. External tools
# ---------------------------------------------------------------------------

def available_tools():
    """The external tools that can run here, and why the others cannot."""
    sys.path.insert(0, str(ROOT / 'backends'))
    import termination                                  # noqa: E402 (needs MAUDE: imports poly)
    ok, why = [], {}
    for t in ('aprove', 'muterm'):
        w = termination.tool_missing(t)
        if w:
            why[t] = w
        else:
            ok.append(t)
    return ok, why


def step_external(file, module, feats, timeout, out_dir, tools, innermost):
    t0 = time.time()
    details = {'route': external_route(feats), 'tools': tools}
    if not tools:
        return stage('external', 'skipped', 'no external tool available (see mtt.py --check)', t0, **details)
    cmd = [sys.executable, str(ROOT / 'backends' / 'termination.py'), file, module, '--tools', ','.join(tools),
           '--timeout', str(timeout), '--json'] + (['--innermost'] if innermost else []) + \
          (['--keep', str(out_dir)] if out_dir else [])
    # the transformations take time too
    code, out, timed_out = run(cmd, timeout * 2 + 120, cwd=str(ROOT / 'backends'))
    if timed_out:
        return stage('external', 'timeout', 'no answer in %s s' % (timeout * 2 + 120), t0, **details)
    res = last_json(out)
    if res is None:
        return stage('external', 'error', 'termination.py failed', t0, output=tail(out), **details)
    details['result'] = {k: v for k, v in res.items() if k != 'proof'}
    details['route'] = res.get('steps', details['route'])
    if out_dir and res.get('proof'):
        path = pathlib.Path(out_dir) / ('%s.external.txt' % module)
        path.write_text(res['proof'])
        details['written'] = str(path)
    a = res.get('answer')
    what = 'steps %s; %s rules%s' % (' '.join(res.get('steps', [])), res.get('rules', '?'),
                                     ', conditional' if res.get('conditional') else '')
    if a == 'YES':
        details['proof'] = res.get('proof', '')
        return stage('external', 'proved', 'YES by %s (%s)' % (res.get('by'), what), t0, **details)
    if a == 'UNSUPPORTED':
        return stage('external', 'not-applicable', ' '.join(maude_strings(res.get('unsupported', ''))), t0, **details)
    if a == 'ERROR' and 'error' in res:
        return stage('external', 'error', res['error'], t0, **details)
    answers = ', '.join('%s %s' % kv for kv in res.get('answers', {}).items())
    note = ' (a NO says nothing about the module: the transformations add rewrites)' if a == 'NO' else ''
    return stage('external', 'not-proved', '%s (%s)%s' % (answers, what, note), t0, **details)


# ---------------------------------------------------------------------------
# The chain
# ---------------------------------------------------------------------------

def mtt(file, module, methods=METHODS, timeout=60, tools=None, innermost=False, run_all=False, out_dir=None,
        poly_call_timeout=20, log=None):
    t0 = time.time()
    big_stack()
    file = str(pathlib.Path(file).resolve())
    res = {'file': file, 'module': module, 'answer': 'UNKNOWN', 'by': None, 'stages': []}
    say = log or (lambda s: None)

    def add(s):
        res['stages'].append(s)
        say(s)
        if s['status'] == 'proved' and res['by'] is None:
            res['answer'], res['by'] = 'YES', s['stage']

    if not pathlib.Path(file).is_file():
        res['answer'], res['error'] = 'ERROR', 'no file %s' % file
        return res
    if out_dir:
        pathlib.Path(out_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='mtt-') as work:
        chain(prepare(file, work), module, methods, timeout, tools, innermost, run_all, out_dir,
              poly_call_timeout, work, res, add, t0)
    res['seconds'] = round(time.time() - t0, 2)
    return res


def chain(file, module, methods, timeout, tools, innermost, run_all, out_dir, poly_call_timeout, work, res,
          add, t0):
    # 0. the module, its scope and its features
    a0 = time.time()
    try:
        feats, scope, file_warnings = analyse(file, module, max(timeout, 60))
    except RuntimeError as e:
        res['answer'], res['error'] = 'ERROR', str(e)
        return
    res['features'] = feats
    if file_warnings:
        res['file_warnings'] = file_warnings
    if scope:
        add(stage('scope', 'unsupported', ' '.join(scope), a0))
        res['answer'] = 'UNSUPPORTED'
        return
    add(stage('scope', 'ok', describe(feats), a0))
    python, no_python = None, None
    for m in METHODS:
        if m not in methods:
            continue
        if res['by'] and not run_all:
            break
        s0 = time.time()
        if m == 'rpo':
            add(step_rpo(file, module, feats, timeout, out_dir))
        elif m in ('poly', 'poly-rpo'):
            if python is None and no_python is None:
                python, no_python = python_with_maude_se()
            if no_python:
                add(stage(m, 'skipped', no_python, s0))
                continue
            add(step_poly(m, file, module, feats, timeout, out_dir, work, python,
                          min(poly_call_timeout, timeout)))
        elif m == 'external':
            use = available_tools()[0] if tools is None else tools
            add(step_external(file, module, feats, timeout, out_dir, use, innermost))


# ---------------------------------------------------------------------------
# --check: what is installed
# ---------------------------------------------------------------------------

def version_line(cmd, timeout=60):
    try:
        code, out, timed_out = run(cmd, timeout)
    except OSError as e:
        return None, str(e)
    first = next((l.strip() for l in out.splitlines() if l.strip()), '')
    return code, first


def check():
    rows, ok = [], True

    def row(name, good, text):
        rows.append(('ok' if good else '--', name, text))

    m = mttenv.get('MAUDE')
    if m:
        code, v = version_line([m, '--version'])
        c2, out, _ = maude_batch('load %s\n%s' % (ROOT / 'rpo.maude', marker('OK')), 120)
        loads = after(out, 'OK') is not None and 'Warning' not in out
        row('MAUDE', code == 0 and loads,
            '%s (version %s)%s' % (m, v, '' if loads else '; cannot load rpo.maude: ' + tail(out, 300)))
        ok = ok and code == 0 and loads
    else:
        row('MAUDE', False, 'not found: required (set MAUDE, or put maude on the PATH)')
        ok = False
    ms = mttenv.get('MAUDE_SE')
    if ms:
        code, v = version_line([ms, '--version'])
        row('MAUDE_SE', code == 0, '%s (version %s); only for run-tests.sh --se' % (ms, v))
    else:
        row('MAUDE_SE', False, 'not set; only for run-tests.sh --se and the SE-RPO[M], POLY[M] examples')
    py = mttenv.get('MTT_PYTHON')
    if py:
        code, v = version_line([py, '-c', 'import sys, importlib.metadata as m; print(sys.version.split()[0], '
                                '" ".join("%s %s" % (p, m.version(p)) for p in ("maude-se", "z3-solver")))'])
        row('MTT_PYTHON', code == 0, '%s (%s)' % (py, v) if code == 0 else '%s: no maude-se (%s)' % (py, v))
    else:
        row('MTT_PYTHON', False, 'not found: POLY and POLY+RPO are skipped (create poly/.venv)')
    j = mttenv.get('JAVA')
    code, v = version_line([j, '-version']) if j else (None, '')
    row('JAVA', bool(j) and code == 0, '%s (%s)' % (j, v) if j else 'not found: no AProVE')
    jar = mttenv.get('APROVE_JAR')
    row('APROVE_JAR', bool(jar) and os.path.isfile(jar), jar or 'not set: no AProVE')
    y = mttenv.get('YICES2')
    code, v = version_line([y, '--version']) if y else (None, '')
    row('YICES2', bool(y) and code == 0, '%s (%s)' % (y, v) if y else 'not found: AProVE without SMT')
    d = mttenv.get('DOCKER')
    if d:
        code, v = version_line([d, '--version'])
        row('DOCKER', code == 0, '%s (%s); MU-TERM image %s' % (d, v, mttenv.get('MUTERM_IMAGE')))
    else:
        row('DOCKER', False, 'not found: no MU-TERM')
    try:
        tools, why = available_tools()
        row('external tools', bool(tools), ', '.join(tools) if tools else '; '.join(why.values()))
    except Exception as e:                                  # noqa: BLE001
        row('external tools', False, str(e))
    w = max(len(r[1]) for r in rows)
    for mark, name, text in rows:
        print('%s %s  %s' % (mark, name.ljust(w), text))
    print('settings: environment, then %s, then the PATH (see mttenv.py)' % mttenv.ENV_FILE)
    return 0 if ok else 3


# ---------------------------------------------------------------------------

def show_stage(s, verbose):
    line = '  %-9s %-14s %s (%.1f s)' % (s['stage'], s['status'], s['summary'], s['seconds'])
    print(line, flush=True)
    d = s.get('details', {})
    if verbose:
        for key in ('warnings', 'advisories'):
            for b in d.get(key, []):
                for k, line in enumerate(b.split('\n')):
                    print(textwrap.fill(line, 100, initial_indent='      ' + ('  ' if k else ''),
                                        subsequent_indent='          '))
        if d.get('route'):
            print('      route: %s' % ' '.join(d['route']))
        if d.get('input') and d['input'] != '':
            print('      input: %s' % d['input'])
        if d.get('output'):
            print('      ' + d['output'].replace('\n', '\n      '))
    if d.get('written'):
        print('      written: %s' % d['written'])


def main():
    ap = argparse.ArgumentParser(description='MTT 2.0: termination of the equations of a Maude module',
                                 epilog='Steps: rpo, poly, poly-rpo, external (see the module docstring).')
    ap.add_argument('file', nargs='?')
    ap.add_argument('module', nargs='?')
    ap.add_argument('--check', action='store_true', help='say which programs are found, and exit')
    ap.add_argument('--methods', default=','.join(METHODS),
                    help='the steps to try, in the chain order (default: %s)' % ','.join(METHODS))
    ap.add_argument('--timeout', type=float, default=60, help='seconds per step (default 60)')
    ap.add_argument('--tools', default=None,
                    help='external tools, in parallel: aprove, muterm, muterm-web (sends the problem to '
                         'an external server). Default: aprove and muterm, those available')
    ap.add_argument('--innermost', action='store_true', help='external tools: innermost, where sound')
    ap.add_argument('--all', action='store_true', help='run every step, also after a proof')
    ap.add_argument('--out', metavar='DIR', help='write the proofs to DIR')
    ap.add_argument('--json', action='store_true', help='the result as one JSON object')
    ap.add_argument('-v', '--verbose', action='store_true', help='the messages of each step')
    a = ap.parse_args()
    if a.check:
        sys.exit(check())
    if not a.file or not a.module:
        ap.error('FILE and MODULE are required (or --check)')
    methods = [m.strip() for m in a.methods.split(',') if m.strip()]
    bad = [m for m in methods if m not in METHODS]
    if bad:
        ap.error('unknown methods %s (known: %s)' % (', '.join(bad), ', '.join(METHODS)))
    tools = [t.strip() for t in a.tools.split(',')] if a.tools else None
    if not a.json:
        print('MTT 2.0: %s in %s' % (a.module, a.file), flush=True)
    try:
        res = mtt(a.file, a.module, methods, a.timeout, tools, a.innermost, a.all, a.out,
                  log=None if a.json else (lambda s: show_stage(s, a.verbose)))
    except RuntimeError as e:
        res = {'file': a.file, 'module': a.module, 'answer': 'ERROR', 'error': str(e)}
    if a.json:
        print(json.dumps(res))
    else:
        if res.get('error'):
            print('error: ' + res['error'])
        fw = res.get('file_warnings', [])
        if fw:
            print('  loading the file gave %d warning%s (with -v: the first ones)' % (len(fw), '' if len(fw) == 1 else 's'))
            if a.verbose:
                for w in fw[:5]:
                    print(textwrap.fill(w, 100, initial_indent='      ', subsequent_indent='          '))
        verdict = {
            'YES': 'YES: the equations of %s terminate (proved by %s)' % (a.module, res.get('by')),
            'UNKNOWN': 'UNKNOWN: no step proved termination',
            'UNSUPPORTED': 'UNSUPPORTED: out of the scope of MTT',
            'ERROR': 'ERROR',
        }[res['answer']]
        print('answer: ' + verdict)
    sys.exit(EXIT[res['answer']])


if __name__ == '__main__':
    main()
