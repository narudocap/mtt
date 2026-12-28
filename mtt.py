#!/usr/bin/env python3
"""MTT 2.0, the Maude Termination Tool: do the equations of a Maude module
terminate, and, with --all, its equations and rules together?

Usage:
    python3 mtt.py FILE MODULE [--all] [--routes R1,R2,...]
                   [--tools aprove,muterm,natt] [--timeout S] [--jobs N]
                   [--keep-going] [--proof FILE] [--out DIR] [--json] [-v]
    python3 mtt.py --check

MTT 1.5's approach, rebuilt: the module is taken by module transformers
that preserve termination downwards (ID-REMOVE, NOSORTS, RL2EQ, MB2OS,
OS2U, UNRAVEL) to rewrite systems in the TPDB format, which AProVE, MU-TERM
and NaTT prove. Where MTT 1.5 followed one path of transformations, chosen by the
user, MTT 2.0 builds every feasible route at once and runs the tools on all
of them in parallel: the first YES wins (backends/termination.py describes
the routes). --routes still chooses some.

The answer is YES (with the route and the tool that proved it), NO (a NO
on the route nosorts when that route changes nothing: see no_transfer in
backends/termination.py), UNKNOWN (no YES), UNSUPPORTED (built-in operators
with arguments, or a variable left side) or ERROR; the exit status is 0, 4,
1, 2 or 3. With a YES or a NO comes the proof, printed before the answer, or
written to the file --proof names: the route, why each of its steps is
sound, the problem and the tool's proof. Any other NO from a tool says
nothing about the module: the transformations add rewrites.

This file only reads the options and prints: termination.termination() does
the work, calling log() for each event (show_event prints it) and announce()
once the routes are chosen; answer_line() and bool_advisory() word the end.

Where the programs are (Maude, AProVE, Yices 2, docker): mttenv.py;
--check says what is found.
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import textwrap

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'backends'))
import mttenv                                         # noqa: E402
import termination                                    # noqa: E402

EXIT = {'YES': 0, 'UNKNOWN': 1, 'UNSUPPORTED': 2, 'ERROR': 3, 'NO': 4}
TOOL_NAMES = termination.TOOL_NAMES


# ---------------------------------------------------------------------------
# --check: what is installed
# ---------------------------------------------------------------------------

def version_line(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    first = next((l.strip() for l in p.stdout.splitlines() if l.strip()), '')
    return p.returncode, first


def check():
    rows, ok = [], True

    def row(name, good, text):
        rows.append(('ok' if good else '--', name, text))

    m = mttenv.get('MAUDE')
    if m:
        code, v = version_line([m, '--version'])
        loads, why = True, ''
        try:
            s = termination.Maude()
            out = s.run('\n'.join('load %s' % (ROOT / f) for f in termination.TRANSFORMERS))
            s.close()
            if 'Warning' in out:
                loads, why = False, out.strip()[-300:]
        except Exception as e:                                  # noqa: BLE001
            loads, why = False, str(e)[-300:]
        row('MAUDE', code == 0 and loads,
            '%s (version %s)%s' % (m, v, '' if loads else '; cannot load the transformers: ' + why))
        ok = ok and code == 0 and loads
    else:
        row('MAUDE', False, 'not found: required (set MAUDE, or put maude on the PATH)')
        ok = False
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
        row('DOCKER', code == 0, '%s (%s)' % (d, v))
    else:
        row('DOCKER', False, 'not found: MU-TERM and NaTT only if installed (MUTERM, NATT)')
    for t in termination.TOOLS:
        why = termination.tool_missing(t)
        row(TOOL_NAMES[t], not why, why or 'available (%s)' % termination.tool_where(t))
    tools = termination.tools_available()
    row('external tools', bool(tools), ', '.join(tools) if tools else
        'none: MTT needs at least one of %s' % ', '.join(TOOL_NAMES[t] for t in termination.TOOLS))
    ok = ok and bool(tools)
    w = max(len(r[1]) for r in rows)
    for mark, name, text in rows:
        print('%s %s  %s' % (mark, name.ljust(w), text))
    print('settings: environment, then %s, then the PATH (see mttenv.py)' % mttenv.ENV_FILE)
    return 0 if ok else 3


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def show_event(e, verbose):
    """A line when a route is built, fails, or a tool answers."""
    if 'tool' in e:
        if e['answer'] == 'STOPPED' and not verbose:
            return
        print('  %-22s %-8s %-8s %6.1f s' % (e['route'], e['tool'], e['answer'], e['seconds']), flush=True)
        return
    st = e.get('status')
    if st in ('error', 'stopped') and (verbose or st == 'error'):
        print('  %-22s %s: %s' % (e['route'], st, e.get('error', '').strip().splitlines()[-1][:100]
                                  if e.get('error', '').strip() else ''), flush=True)
    elif st == 'duplicate' and verbose:
        print('  %-22s the same problem as %s' % (e['route'], e['same_as']), flush=True)
    elif st == 'no tool' and verbose:
        print('  %-22s no tool takes its problem' % e['route'], flush=True)


def show_routes(res, verbose):
    rs = res.get('routes_planned', [])
    for r in rs:
        print('  route %-17s %s' % (r['route'], ' '.join(r['steps']) or '(no transformation)'))
    if verbose:
        for name, why in sorted(res.get('excluded', {}).items()):
            print('  not %-19s %s' % (name, why))


def answer_line(res):
    a = res['answer']
    if a == 'YES':
        by = res['by']
        what = res.get('checked', 'equations')
        under = {'innermost': ', under Maude\'s strategy (innermost)',
                 'innermost+cs': ', under Maude\'s strategies (innermost context-sensitive)',
                 'cs': ', under Maude\'s strategies (context-sensitive)'}.get(res.get('strategy'), '')
        return 'YES: the %s of %s terminate%s (route %s, %s)' % (
            what, res['module'], under, by['route'], TOOL_NAMES.get(by['tool'], by['tool']))
    if a == 'NO':
        by = res['by']
        return 'NO: the %s of %s %s (route %s, %s)' % (
            res.get('checked', 'equations'), res['module'],
            'are not operationally terminating' if res.get('operational') else 'do not terminate',
            by['route'], TOOL_NAMES.get(by['tool'], by['tool']))
    if a == 'UNKNOWN':
        return 'UNKNOWN: neither termination nor non-termination could be proved'
    if a == 'UNSUPPORTED':
        return 'UNSUPPORTED: ' + '; '.join(res.get('unsupported', []))
    return 'ERROR: ' + res.get('error', '')


def main():
    ap = argparse.ArgumentParser(description='MTT 2.0: termination of the equations (with --all, and rules) '
                                             'of a Maude module',
                                 epilog='Routes: %s (see backends/termination.py).' % ', '.join(termination.ROUTE_NAMES))
    ap.add_argument('file', nargs='?')
    ap.add_argument('module', nargs='?')
    ap.add_argument('--check', action='store_true', help='say which programs are found, and exit')
    ap.add_argument('--all', action='store_true',
                    help='for a system module, check its equations and rules together (default: its equations)')
    ap.add_argument('--routes', help='the routes to try, comma-separated (default: every feasible one)')
    ap.add_argument('--tools', default=None,
                    help='the tools to run, comma-separated, of aprove, muterm and natt '
                         '(e.g. aprove,natt); default: those installed')
    ap.add_argument('--timeout', type=float, default=60, help='seconds per tool run (default 60)')
    ap.add_argument('--jobs', type=int, default=6, help='tool runs at a time (default 6)')
    ap.add_argument('--keep-going', action='store_true',
                    help='do not stop at the first YES: every route and tool to the end (to compare them)')
    ap.add_argument('--proof', metavar='FILE',
                    help='write the proof to FILE (default: it is printed before the answer)')
    ap.add_argument('--out', metavar='DIR', help='keep the TPDB problems and the proof in DIR')
    ap.add_argument('--json', action='store_true', help='the result as one JSON object')
    ap.add_argument('-v', '--verbose', action='store_true', help='the routes left out, and why; failures')
    a = ap.parse_args()
    if a.check:
        sys.exit(check())
    if not a.file or not a.module:
        ap.error('FILE and MODULE are required (or --check)')
    tools = [t.strip() for t in a.tools.split(',')] if a.tools else termination.tools_available()
    unknown = [t for t in tools if t not in termination.TOOLS]
    if unknown:
        ap.error('unknown tool %s: --tools takes %s, comma-separated' % (', '.join(unknown), ','.join(termination.TOOLS)))
    if not tools:
        print('MTT 2.0: no termination tool is installed (%s); mtt.py --check says what is missing.'
              % ', '.join(TOOL_NAMES[t] for t in termination.TOOLS), file=sys.stderr)
        sys.exit(EXIT['ERROR'])
    file = str(pathlib.Path(a.file).resolve())
    termination.install_signal_handlers()     # a stopped run stops its tools too
    if not pathlib.Path(file).is_file():
        res = {'file': a.file, 'module': a.module, 'answer': 'ERROR', 'error': 'no file %s' % a.file}
    else:
        if not a.json:
            print('MTT 2.0: %s in %s' % (a.module, a.file), flush=True)
        state = {'shown': False}

        def log(e):
            if a.json:
                return
            show_event(e, a.verbose)

        try:
            res = termination.termination(file, a.module, rules=a.all, route_names=a.routes,
                                          tools=tools, timeout=a.timeout, jobs=a.jobs, keep_going=a.keep_going,
                                          out_dir=a.out, log=log,
                                          announce=None if a.json else
                                          (lambda r: announce(r, a.verbose, state)))
        except (RuntimeError, ValueError) as e:
            res = {'file': a.file, 'module': a.module, 'answer': 'ERROR', 'error': str(e)}
    if a.proof and res.get('proof') and a.json:
        pathlib.Path(a.proof).write_text(res['proof'])
    if a.json:
        print(json.dumps(res))
    else:
        fw = res.get('file_warnings', [])
        if fw:
            print('  loading the file gave %d warning%s%s' % (len(fw), '' if len(fw) == 1 else 's',
                                                           ':' if a.verbose else ' (-v shows them)'))
            if a.verbose:
                for w in fw[:5]:
                    print(textwrap.fill(w, 100, initial_indent='      ', subsequent_indent='          '))
        if res.get('tools_missing') and a.verbose:
            for t, w in res['tools_missing'].items():
                print('  no %s: %s' % (t, w))
        if res.get('proof'):
            if a.proof:
                pathlib.Path(a.proof).write_text(res['proof'])
                print('  proof: %s' % a.proof)
            else:
                print()
                print(res['proof'])
        if res.get('proof_written'):
            print('  proof also in %s' % res['proof_written'])
        adv = bool_advisory(res)
        if adv:
            print(textwrap.fill('advisory: ' + adv, 100, subsequent_indent='  '))
        if res.get('seconds') is not None:
            print('answer (%.1f s): %s' % (res['seconds'], answer_line(res)))
        else:
            print('answer: ' + answer_line(res))
    sys.exit(EXIT[res['answer']])


def bool_advisory(res):
    """When BOOL's _==_ and _=/=_ (BOOL is included by default) keep a NO on
    route nosorts from being the module's, or BOOL's assoc/comm axioms rule
    that route out: a hint to leave BOOL out, if the module does not use it."""
    f = res.get('features', {})
    if res.get('answer') in ('YES', 'NO') or not f.get('bool_specials'):
        return ''
    # only when BOOL is all that stands in the way: its sort and its specials
    # block the NO, or its axioms (no other operator has any) rule nosorts out
    no_nosorts = any(r['route'] == 'nosorts' and any(x['answer'] == 'NO' for x in r.get('answers', {}).values())
                     for r in res.get('routes', [])) \
        and set(f.get('no_transfer', [])) <= {'2 sorts', 'special operators with arguments'}
    excluded = 'assoc/comm' in res.get('excluded', {}).get('nosorts', '') and not f.get('axioms_own')
    if not (no_nosorts or excluded):
        return ''
    if no_nosorts:      # one sort is needed: TRUTH-VALUE would bring Bool back
        return ('the module includes BOOL (as by default), with its sort Bool and the special operators '
                '_==_ and _=/=_: a NO on route nosorts is then not about the module. If the module does not '
                'use BOOL, put "set include BOOL off ." before it.')
    return ('the module includes BOOL (as by default), whose assoc/comm axioms, with the conditions, rule '
            'route nosorts out. If the module does not use BOOL\'s operators, put "set include BOOL off ." '
            'before it ("protecting TRUTH-VALUE ." gives the sort Bool, true and false without them).')


def announce(res, verbose, state):
    """Before the routes run: the module's features and the routes."""
    print('  module  %s' % termination.describe(res['features']), flush=True)
    show_routes(res, verbose)
    sys.stdout.flush()


if __name__ == '__main__':
    main()
