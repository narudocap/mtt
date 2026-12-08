#!/usr/bin/env python3
"""Tests of SE-RPO (se-rpo.maude, se-rpo.py): on the examples of
the Nipkow specs (../rpo-test/specs/), the running example of
docs/termination-algorithms.tex in its first form (with _*_, half and log), TPDB AC12 and a handful of TPDB problems, the order
SE-RPO finds must be judged by RPO's NuITP check (rpoScore: contradicted,
then not proved) at least as well as RPO's (rpoSearch).

Usage: .venv/bin/python se-rpo-test.py [--solver z3|yices] [--order pref|model] [substring ...]
With --order pref (the default) the attributes must also be identical to
RPO's (the same decisions); with --order model, the score at least as good.
Prints one line per problem (scores, times, solver calls) and PASS/FAIL, and
writes se-rpo-test.maude, which replays the models found (no solver needed)
and checks the same in the experimental Maude: every reduction there gives
true.
"""
import importlib.util, os, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
MT = HERE.parent
TPDB = HERE / 'tpdb-samples'      # the TPDB problems used here (from mtt-docs' benchmark)
spec = importlib.util.spec_from_file_location('serpo', HERE / 'se-rpo.py')
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

SPECS = ['nipkow-nat', 'nipkow-list', 'insort', 'msort', 'stability', 'uniqueness', 'selection',
         'nipkow-tree', 'bst', 'nipkow-map', 'tree23', 'rbt', 'avl', 'setops', 'braun', 'trie',
         'quicksort']
# The specs import one another: each is loaded after those before it, as in
# ../rpo-test/rpo-test.maude.
SPEC_FILES = [MT / 'rpo-test' / 'specs' / (f + '.maude') for f in SPECS]
PROBLEMS = [(SPEC_FILES[:i + 1], f.upper()) for i, f in enumerate(SPECS)]
PROBLEMS += [(HERE / 'se-rpo-test-modules.maude', 'SE-NAT-AC'),
             (HERE / 'se-rpo-test-modules.maude', 'SE-AC12'),
             (HERE / 'se-rpo-test-modules.maude', 'SE-TIE-FG'),
             (HERE / 'se-rpo-test-modules.maude', 'SE-TIE-LEX')]
for f in ['aprove-ac-04-ac01', 'aprove-ac-04-ac04', 'aprove-ac-04-ac05', 'aprove-ac-04-ac21',
          'mixed-ac-sequent-modulo', 'mixed-ac-bag-nokinds', 'mixed-c-peano-nat-nosorts',
          'der95-06', 'sk90-2-11']:
    p = TPDB / ('tpdb-%s.maude' % f)
    PROBLEMS.append((p, S.re.search(r'^fmod (\S+) is', p.read_text(), S.re.M).group(1)))


def lesseq(a, b):
    return a[0] < b[0] or (a[0] == b[0] and a[1] <= b[1])


def run(filters, solver, order):
    se = S.MaudeSE(solver)
    rows, replay = [], []
    for path, mod in PROBLEMS:
        if filters and not any(f in mod.lower() or f in mod for f in filters):
            continue
        exp = S.ExpMaude()
        try:
            r = S.se_rpo([str(p) for p in path] if isinstance(path, list) else str(path), mod, exp=exp, se=se,
                         order=order)
            if 'error' in r:
                rows.append((mod, False, 'error: ' + r['error'][:300]))
                continue
            t0 = time.time()
            run_mod = exp.module
            exp.run("fmod %s-REF is pr %s . op SR : -> Module [memo] . "
                    "eq SR = rpoSearch(upModule('%s, true)) . endfm" % (run_mod, run_mod, mod))
            exp.module = run_mod + '-REF'
            smt = tuple(int(x) for x in exp.red('rpoScore(rpoNuitp, SR)').split())
            t_smt = time.time() - t0
            same = exp.red('seAttrs(seOrder(PB, %s)) == seAttrs(SR)' % r['model']) in ('true', '(true).Bool')
        finally:
            exp.close()
        se_score = (r['contradicted'], r['unproved'])
        # --order model: at least as good as RPO; --order pref: the
        # same attributes as RPO's.
        ok = lesseq(se_score, smt) and (order == 'model' or same)
        rows.append((mod, ok, 'SE-RPO %d/%d (%.1f s, %d solves, %d calls)  RPO %d/%d (%.1f s)  %s'
                     % (se_score[1], se_score[0], r['seconds'], r['solves'], r['solver_calls'],
                        smt[1], smt[0], t_smt, 'same attributes' if same else 'other attributes')))
        replay.append((path, mod, r['model']))
        print('%-32s %s  %s' % (mod, 'PASS' if ok else 'FAIL', rows[-1][2]), flush=True)
    return rows, replay


def write_replay(replay, solver, order):
    check = ('the order read off the model has the same rpo and lex attributes as\n'
             '---- RPO\'s (rpoSearch)' if order == 'pref' else
             'the score of the order of the model (contradicted, not proved;\n'
             '---- RPO\'s NuITP check) is at most that of RPO (rpoSearch)')
    lines = ['---- env -u MAUDE_LIB /Users/duran/Maude/2026-11-23/maude se-rpo-test.maude',
             '---- Written by se-rpo-test.py: the orders SE-RPO found (Maude-SE, %s,' % solver,
             '---- --order %s), replayed without the solver. Each check: %s.' % (order, check),
             '---- Every reduction gives true.',
             'load se-rpo.maude']
    files = []
    for path, _, _ in replay:
        for p in (path if isinstance(path, list) else [path]):
            if p not in files and p.name != 'se-rpo-test-modules.maude':
                files.append(p)
    files.append(HERE / 'se-rpo-test-modules.maude')
    lines += ['load %s' % os.path.relpath(p, HERE) for p in files]     # relative: the repository moves
    lines += ['',
              'fmod SE-RPO-TEST is',
              '  pr SE-RPO-CORE .',
              '  op atMost : NatList NatList -> Bool .',
              '  eq atMost(C:Nat U:Nat, C\':Nat U\':Nat) = C < C\' or (C == C\' and U <= U\') .',
              '  op seCheck : Qid SeModel -> Bool .',
              '  eq seCheck(Q:Qid, MD:SeModel)',
              ('    = seAttrs(seOrder(seProblem(upModule(Q, true)), MD)) == seAttrs(rpoSearch(upModule(Q, true))) .'
               if order == 'pref' else
               '    = atMost(rpoScore(rpoNuitp, seOrder(seProblem(upModule(Q, true)), MD)),\n'
               '             rpoScore(rpoNuitp, rpoSearch(upModule(Q, true)))) .'),
              'endfm', '']
    for _, mod, model in replay:
        lines.append("red seCheck('%s, %s) ." % (mod, model))
    lines.append('quit')
    (HERE / 'se-rpo-test.maude').write_text('\n'.join(lines) + '\n')


def main():
    filters = sys.argv[1:]
    solver, order = 'z3', 'pref'
    if '--solver' in filters:
        i = filters.index('--solver'); solver = filters[i + 1]; del filters[i:i + 2]
    if '--order' in filters:
        i = filters.index('--order'); order = filters[i + 1]; del filters[i:i + 2]
    rows, replay = run(filters, solver, order)
    if not filters:
        write_replay(replay, solver, order)
    bad = [r for r in rows if not r[1]]
    print('%d problems, %d PASS, %d FAIL' % (len(rows), len(rows) - len(bad), len(bad)))
    for r in bad:
        print('FAIL', r[0], r[2])


if __name__ == '__main__':
    S.deep(main)
