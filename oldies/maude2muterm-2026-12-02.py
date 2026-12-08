#!/usr/bin/env python3
"""maude2muterm.py: flatten a Maude module and write it in the TPDB format
that MU-TERM 5.0 reads.

Usage:
  maude2muterm.py FILE MODULE [-o OUT] [--rules] [--unravel]
                  [--innermost] [--maude PATH]

FILE is loaded by Maude (its `load` commands are followed, relative to the
file's folder) and MODULE is flattened with upModule(MODULE, true). The
TPDB problem goes to OUT (default: stdout); a report of what was kept,
changed or dropped goes to stderr, one line per item, prefixed with
"maude2muterm: ". Exit status: 0 converted, 1 rejected (the report says
why), 2 usage or Maude error.

Why TPDB and not MU-TERM's OBJ/Maude syntax: the OBJ/Maude reader of
MU-TERM 5.0 (both binaries we have, Mar and Apr 2024) is broken. Every
module it accepts crashes with "src/Parser/OBJ/Parser.hs:...: Missing
field in record construction trsEquations" (or "Prelude.!!: index too
large" with strat attributes, or "Term f(X) has no least sort" when a
subsort is needed), so the module is translated to TPDB here.

Translation (sorts are erased, so a YES is sound for the Maude module, but
a NO is not conclusive when the module has subsorts, several sorts, or
memberships, or when something below is dropped):
  eq / ceq              rules l -> r, conditional rules l -> r | c1, ..., ck
                        with (CONDITIONTYPE ORIENTED):
    t := u              u -> t
    a = b               a -> b if b is a constructor term (no defined symbol;
                        this covers Boolean conditions, `if C` = `C = true`),
                        b -> a if only a is one, otherwise a -> Z, b -> Z
                        with a fresh variable Z (Maude normalizes both sides)
    t : S               dropped (the rule applies more often; sound for YES)
  rl / crl              only with --rules (t => p conditions become t -> p)
  mb / cmb              dropped (sorts are erased; sound for YES)
  owise                 the restriction is dropped (sound for YES)
  nonexec               equation dropped
  assoc comm / comm / assoc   (THEORY (AC f)) / (C f) / (A f); flattened
                        arguments of assoc operators are rebuilt right-nested
  id:, left-id:, right-id:, idem   rejected (apply ID-REMOVE first)
  strat (i1 ... 0)      (STRATEGY CONTEXTSENSITIVE (f i1 ...)): the
                        non-zero positions; a strat ending without 0 is kept
                        as is (CSR then also rewrites at the root)
  --innermost           (STRATEGY INNERMOST) (not with strat attributes)
  iter                  s_^3(X) is written s_(s_(s_(X)))
  BOOL                  equations of _and_, _or_, _xor_, not_, _implies_ are
                        kept only if those operators are used;
                        if_then_else_fi gets its two rules, with
                        context-sensitive strategy (1) if the problem is
                        already context-sensitive; _==_ and _=/=_ stay free
                        (never reduced: a warning, YES may be unsound)
  other built-ins (special attribute: Nat, Int, String, Qid ...) rejected
MU-TERM drops the conditions of a conditional system that also has a theory
(AC, C, A) or a context-sensitive strategy (it then answers NO for "extra
variables"), and it answers MAYBE at once for join (-><-) conditions. In
the first case, and always with --unravel, conditional rules are unraveled
(Ohlebusch's U_i symbols, with replacement map {1} for them), which proves
operational termination of the deterministic CTRS when the result
terminates.

Names: operator and variable names are kept when TPDB accepts them; other
characters are written uNN_ (code point); overloaded names with several
arities get _<arity>; variables that clash with an operator name get a
"v" prefix. The renaming is reported.

Maude: /Users/duran/Maude/2026-11-23/maude, run with MAUDE_LIB unset.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile

MAUDE = '/Users/duran/Maude/2026-11-23/maude'

# Serializer, at the metalevel: one line per sort, subsort, operator,
# equation, membership and rule. Terms in prefix, one token per symbol:
#   C name sort | V name sort | A name n t1 ... tn
# Conditions after the right-hand side: = t t | := t t | : t sort | => t t
SERIALIZER = r'''
fmod MAUDE2MUTERM-SERIALIZER is
  pr META-LEVEL .
  pr CONVERSION .
  op m2tModule : Module -> String .
  op m2tSorts : SortSet -> String .
  op m2tSubs : SubsortDeclSet -> String .
  op m2tOps : OpDeclSet -> String .
  op m2tEqs : EquationSet -> String .
  op m2tMbs : MembAxSet -> String .
  op m2tRls : RuleSet -> String .
  op m2tT : Term -> String .
  op m2tTs : NeTermList -> String .
  op m2tN : NeTermList -> Nat .
  op m2tLen : TypeList -> Nat .
  op m2tA : AttrSet -> String .
  op m2tNL : NatList -> String .
  op m2tC : Condition -> String .
  op m2tFlag : AttrSet -> String .
  op m2tModule : ResultPair -> String .

  eq m2tModule(M:Module)
   = "BEGIN\n" + m2tSorts(getSorts(M:Module)) + m2tSubs(getSubsorts(M:Module))
     + m2tOps(getOps(M:Module)) + m2tEqs(getEqs(M:Module)) + m2tMbs(getMbs(M:Module))
     + m2tRls(getRls(M:Module)) + "END\n" .

  eq m2tSorts(none) = "" .
  eq m2tSorts(S:Sort ; SS:SortSet) = "SORT " + string(S:Sort) + "\n" + m2tSorts(SS:SortSet) .

  eq m2tSubs(none) = "" .
  eq m2tSubs(subsort S:Sort < S':Sort . SD:SubsortDeclSet)
   = "SUB " + string(S:Sort) + " " + string(S':Sort) + "\n" + m2tSubs(SD:SubsortDeclSet) .

  eq m2tOps(none) = "" .
  eq m2tOps(op F:Qid : TL:TypeList -> T:Type [AS:AttrSet] . OD:OpDeclSet)
   = "OP " + string(F:Qid) + " " + string(m2tLen(TL:TypeList), 10) + " " + string(T:Type)
     + m2tA(AS:AttrSet) + "\n" + m2tOps(OD:OpDeclSet) .

  eq m2tLen(nil) = 0 .
  eq m2tLen(T:Type TL:TypeList) = s m2tLen(TL:TypeList) .

  eq m2tA(none) = "" .
  eq m2tA(assoc AS:AttrSet) = " assoc" + m2tA(AS:AttrSet) .
  eq m2tA(comm AS:AttrSet) = " comm" + m2tA(AS:AttrSet) .
  eq m2tA(idem AS:AttrSet) = " idem" + m2tA(AS:AttrSet) .
  eq m2tA(iter AS:AttrSet) = " iter" + m2tA(AS:AttrSet) .
  eq m2tA(id(T:Term) AS:AttrSet) = " id" + m2tA(AS:AttrSet) .
  eq m2tA(left-id(T:Term) AS:AttrSet) = " left-id" + m2tA(AS:AttrSet) .
  eq m2tA(right-id(T:Term) AS:AttrSet) = " right-id" + m2tA(AS:AttrSet) .
  eq m2tA(strat(NL:NeNatList) AS:AttrSet) = " strat:" + m2tNL(NL:NeNatList) + m2tA(AS:AttrSet) .
  eq m2tA(frozen(NL:NeNatList) AS:AttrSet) = " frozen:" + m2tNL(NL:NeNatList) + m2tA(AS:AttrSet) .
  eq m2tA(special(HL:NeHookList) AS:AttrSet) = " special" + m2tA(AS:AttrSet) .
  eq m2tA(ctor AS:AttrSet) = " ctor" + m2tA(AS:AttrSet) .
  eq m2tA(owise AS:AttrSet) = " owise" + m2tA(AS:AttrSet) .
  eq m2tA(nonexec AS:AttrSet) = " nonexec" + m2tA(AS:AttrSet) .
  eq m2tA(A:Attr AS:AttrSet) = m2tA(AS:AttrSet) [owise] .

  eq m2tNL(N:Nat) = string(N:Nat, 10) .
  eq m2tNL(N:Nat NL:NeNatList) = string(N:Nat, 10) + "," + m2tNL(NL:NeNatList) .

  eq m2tT(C:Constant) = " C " + string(getName(C:Constant)) + " " + string(getType(C:Constant)) .
  eq m2tT(V:Variable) = " V " + string(getName(V:Variable)) + " " + string(getType(V:Variable)) .
  eq m2tT(F:Qid[TL:NeTermList])
   = " A " + string(F:Qid) + " " + string(m2tN(TL:NeTermList), 10) + m2tTs(TL:NeTermList) .
  eq m2tTs(T:Term) = m2tT(T:Term) .
  eq m2tTs((T:Term, TL:NeTermList)) = m2tT(T:Term) + m2tTs(TL:NeTermList) .
  eq m2tN(T:Term) = 1 .
  eq m2tN((T:Term, TL:NeTermList)) = s m2tN(TL:NeTermList) .

  eq m2tC(nil) = "" .
  eq m2tC(T:Term = T':Term /\ C:Condition) = " =" + m2tT(T:Term) + m2tT(T':Term) + m2tC(C:Condition) .
  eq m2tC(T:Term := T':Term /\ C:Condition) = " :=" + m2tT(T:Term) + m2tT(T':Term) + m2tC(C:Condition) .
  eq m2tC(T:Term => T':Term /\ C:Condition) = " =>" + m2tT(T:Term) + m2tT(T':Term) + m2tC(C:Condition) .
  eq m2tC(T:Term : S:Sort /\ C:Condition) = " :" + m2tT(T:Term) + " " + string(S:Sort) + m2tC(C:Condition) .

  eq m2tFlag(AS:AttrSet) = if m2tA(AS:AttrSet) == "" then " -" else m2tA(AS:AttrSet) fi .

  eq m2tEqs(none) = "" .
  eq m2tEqs(eq L:Term = R:Term [AS:AttrSet] . ES:EquationSet)
   = "EQ" + m2tFlag(AS:AttrSet) + " |" + m2tT(L:Term) + m2tT(R:Term) + m2tC(nil) + "\n" + m2tEqs(ES:EquationSet) .
  eq m2tEqs(ceq L:Term = R:Term if C:Condition [AS:AttrSet] . ES:EquationSet)
   = "EQ" + m2tFlag(AS:AttrSet) + " |" + m2tT(L:Term) + m2tT(R:Term) + m2tC(C:Condition) + "\n" + m2tEqs(ES:EquationSet) .

  eq m2tMbs(none) = "" .
  eq m2tMbs(mb T:Term : S:Sort [AS:AttrSet] . MS:MembAxSet) = "MB" + m2tMbs(MS:MembAxSet) .
  eq m2tMbs(cmb T:Term : S:Sort if C:Condition [AS:AttrSet] . MS:MembAxSet) = "MB" + m2tMbs(MS:MembAxSet) .

  eq m2tRls(none) = "" .
  eq m2tRls(rl L:Term => R:Term [AS:AttrSet] . RS:RuleSet)
   = "RL" + m2tFlag(AS:AttrSet) + " |" + m2tT(L:Term) + m2tT(R:Term) + "\n" + m2tRls(RS:RuleSet) .
  eq m2tRls(crl L:Term => R:Term if C:Condition [AS:AttrSet] . RS:RuleSet)
   = "RL" + m2tFlag(AS:AttrSet) + " |" + m2tT(L:Term) + m2tT(R:Term) + m2tC(C:Condition) + "\n" + m2tRls(RS:RuleSet) .
endfm
'''

BOOL_OPS = {'_and_', '_or_', '_xor_', 'not_', '_implies_'}
TPDB_KEYWORDS = {'VAR', 'RULES', 'THEORY', 'STRATEGY', 'CONTEXTSENSITIVE',
                 'EQUATIONS', 'INNERMOST', 'OUTERMOST', 'CONDITIONTYPE',
                 'ORIENTED', 'JOIN', 'SEMI-EQUATIONAL', 'AC', 'A', 'C'}
SAFE = re.compile(r"[A-Za-z0-9_+*/<>.;:'^&!?]")

report_lines = []


def note(msg):
    report_lines.append(msg)


class Reject(Exception):
    pass


# ---------------------------------------------------------------- Maude

def run_maude(maude, path, module):
    path = os.path.abspath(path)
    folder = os.path.dirname(path)
    with tempfile.TemporaryDirectory(prefix='maude2muterm-') as tmp:
        ser = os.path.join(tmp, 'serializer.maude')
        with open(ser, 'w') as f:
            f.write(SERIALIZER)
        # A copy of FILE without quit commands (test files end with one),
        # with relative loads made absolute.
        copy = os.path.join(tmp, 'input.maude')
        with open(path, errors='replace') as f:
            text = f.read()
        text = re.sub(r'(?m)^\s*(quit|q)\s*\.?\s*$', '', text)

        def absload(m):
            target = m.group(2)
            if not os.path.isabs(target):
                target = os.path.join(folder, target)
            return m.group(1) + target
        text = re.sub(r'(?m)^(\s*(?:load|sload|in)\s+)(\S+)', absload, text)
        with open(copy, 'w') as f:
            f.write(text)
        cmd = os.path.join(tmp, 'run.maude')
        with open(cmd, 'w') as f:
            f.write('load %s\nload %s\n' % (ser, copy))
            f.write('set show command off .\nset show stats off .\n')
            f.write("red in MAUDE2MUTERM-SERIALIZER : m2tModule(upModule('%s, true)) .\n"
                    % module.replace('`', '``'))
            f.write('quit .\n')
        env = dict(os.environ)
        env.pop('MAUDE_LIB', None)
        p = subprocess.run([maude, '-no-banner', '-no-advise', '-no-wrap', cmd],
                           cwd=folder, env=env, capture_output=True, text=True)
    out = p.stdout
    m = re.search(r'result String: "((?:[^"\\]|\\.)*)"', out)
    if not m:
        raise RuntimeError('Maude did not flatten module %s:\n%s%s'
                           % (module, out[-3000:], p.stderr[-2000:]))
    s = m.group(1)
    s = re.sub(r'\\(.)', lambda g: {'n': '\n', 't': '\t'}.get(g.group(1), g.group(1)), s)
    body = s.split('BEGIN\n', 1)[1].rsplit('END\n', 1)[0]
    return body


# ---------------------------------------------------------------- parsing

def unquote_name(q):
    # Qid text: backquotes escape ( ) [ ] { } , and space.
    return re.sub(r'`(.)', r'\1', q)


def parse_term(toks, i):
    k = toks[i]
    if k in ('C', 'V'):
        return (k, unquote_name(toks[i + 1]), toks[i + 2]), i + 3
    if k == 'A':
        name, n = unquote_name(toks[i + 1]), int(toks[i + 2])
        i += 3
        args = []
        for _ in range(n):
            t, i = parse_term(toks, i)
            args.append(t)
        return ('A', name, args), i
    raise ValueError('bad term token %r' % k)


def parse_stmt(line):
    toks = line.split()
    bar = toks.index('|')
    attrs = [a for a in toks[1:bar] if a != '-']
    i = bar + 1
    lhs, i = parse_term(toks, i)
    rhs, i = parse_term(toks, i)
    conds = []
    while i < len(toks):
        k = toks[i]
        if k == ':':
            t, i = parse_term(toks, i + 1)
            conds.append((':', t, toks[i]))
            i += 1
        else:
            a, i = parse_term(toks, i + 1)
            b, i = parse_term(toks, i)
            conds.append((k, a, b))
    return {'attrs': attrs, 'lhs': lhs, 'rhs': rhs, 'conds': conds}


def parse_dump(body):
    mod = {'sorts': [], 'subs': [], 'ops': [], 'eqs': [], 'rls': [], 'mbs': 0}
    for line in body.splitlines():
        if not line.strip():
            continue
        tag = line.split()[0]
        if tag == 'SORT':
            mod['sorts'].append(line.split()[1])
        elif tag == 'SUB':
            mod['subs'].append(tuple(line.split()[1:3]))
        elif tag == 'OP':
            t = line.split()
            mod['ops'].append({'name': unquote_name(t[1]), 'arity': int(t[2]),
                               'result': t[3], 'attrs': t[4:]})
        elif tag == 'EQ':
            mod['eqs'].append(parse_stmt(line))
        elif tag == 'RL':
            mod['rls'].append(parse_stmt(line))
        elif tag.startswith('MB'):
            mod['mbs'] += line.count('MB')
    return mod


# ---------------------------------------------------------------- terms
# Internal terms: ('V', name) or ('F', name, arity, [args])

def syms_of(t, acc):
    if t[0] == 'F':
        acc.add((t[1], t[2]))
        for a in t[3]:
            syms_of(a, acc)
    return acc


def vars_of(t, acc):
    if t[0] == 'V':
        if t[1] not in acc:
            acc.append(t[1])
    else:
        for a in t[3]:
            vars_of(a, acc)
    return acc


class Converter:
    def __init__(self, mod, args):
        self.mod = mod
        self.args = args
        self.ops = {}           # (name, arity) -> merged attrs
        for o in mod['ops']:
            key = (o['name'], o['arity'])
            self.ops.setdefault(key, set()).update(o['attrs'])
        self.arities = {}
        for (n, a) in self.ops:
            self.arities.setdefault(n, set()).add(a)
        self.used_specials = set()

    # Maude metaterm -> internal term; variable names carry their sort.
    def term(self, t):
        if t[0] == 'V':
            return ('V', (t[1], t[2]))
        if t[0] == 'C':
            return ('F', t[1], 0, [])
        name, args = t[1], [self.term(a) for a in t[2]]
        key = (name, len(args))
        if key not in self.ops:
            m = re.fullmatch(r'(.*)\^(\d+)', name)
            if m and (m.group(1), 1) in self.ops and len(args) == 1:
                r = args[0]
                for _ in range(int(m.group(2))):
                    r = ('F', m.group(1), 1, [r])
                return r
            # flattened assoc operator: rebuild right-nested
            if len(args) > 2 and (name, 2) in self.ops and 'assoc' in self.ops[(name, 2)]:
                r = args[-1]
                for a in reversed(args[:-1]):
                    r = ('F', name, 2, [a, r])
                return r
        return ('F', name, len(args), args)

    def convert(self):
        a = self.args
        mod = self.mod
        stmts = []      # (kind, lhs, rhs, conds) internal terms
        n_owise = n_nonexec = n_memb_cond = 0
        sources = [('eq', s) for s in mod['eqs']]
        if a.rules:
            sources += [('rl', s) for s in mod['rls']]
        elif mod['rls']:
            note('dropped %d rewrite rules (rl/crl); use --rules to keep them'
                 % len(mod['rls']))
        for kind, s in sources:
            if 'nonexec' in s['attrs']:
                n_nonexec += 1
                continue
            if 'owise' in s['attrs']:
                n_owise += 1
            conds = []
            for c in s['conds']:
                if c[0] == ':':
                    n_memb_cond += 1
                    continue
                conds.append((c[0], self.term(c[1]), self.term(c[2])))
            stmts.append((kind, self.term(s['lhs']), self.term(s['rhs']), conds))
        if n_nonexec:
            note('dropped %d nonexec statements' % n_nonexec)
        if n_owise:
            note('owise restriction dropped from %d equations (sound for YES)' % n_owise)
        if n_memb_cond:
            note('dropped %d membership conditions t : S (sound for YES)' % n_memb_cond)
        if mod['mbs']:
            note('dropped %d membership axioms (mb/cmb); sorts are erased (sound for YES)'
                 % mod['mbs'])

        # BOOL: keep its equations only if its operators are used elsewhere.
        def stmt_syms(st):
            acc = set()
            syms_of(st[1], acc)
            syms_of(st[2], acc)
            for c in st[3]:
                syms_of(c[1], acc)
                syms_of(c[2], acc)
            return acc
        # (BOOL is there when true is the built-in constant.)
        boolish = [st for st in stmts if st[1][0] == 'F' and st[1][1] in BOOL_OPS]
        if boolish and 'special' in self.ops.get(('true', 0), set()):
            others = [st for st in stmts if st not in boolish]
            used = set()
            for st in others:
                used |= {n for (n, _) in stmt_syms(st)}
            closure = set(used & BOOL_OPS)
            changed = True
            while changed:
                changed = False
                for st in boolish:
                    if st[1][1] in closure:
                        new = {n for (n, _) in stmt_syms(st)} & BOOL_OPS
                        if not new <= closure:
                            closure |= new
                            changed = True
            kept = [st for st in boolish if st[1][1] in closure]
            if len(kept) < len(boolish):
                note('dropped %d BOOL equations of unused operators (%s)'
                     % (len(boolish) - len(kept),
                        ', '.join(sorted(BOOL_OPS - closure)) or '-'))
            stmts = others + kept
            if kept:
                note('kept %d BOOL equations (%s)' % (len(kept), ', '.join(sorted(closure))))

        # Symbols used, built-ins.
        used = set()
        for st in stmts:
            used |= stmt_syms(st)
        problems = []
        for key in sorted(used):
            attrs = self.ops.get(key, set())
            if 'special' in attrs:
                name = key[0]
                if name in ('true', 'false') and key[1] == 0:
                    continue
                if name == 'if_then_else_fi':
                    self.used_specials.add(name)
                    continue
                if name in ('_==_', '_=/=_'):
                    self.used_specials.add(name)
                    note('WARNING: built-in %s is kept as a free symbol (never reduced); '
                         'a YES may be unsound' % name)
                    continue
                problems.append('built-in operator %s/%d (special attribute)' % key)
        theory = {}
        strat = {}
        for key in sorted(used):
            attrs = self.ops.get(key, set())
            for bad in ('id', 'left-id', 'right-id', 'idem'):
                if bad in attrs:
                    problems.append('%s attribute of %s (apply ID-REMOVE first)'
                                    % (bad + (':' if 'id' in bad else ''), key[0]))
            if 'assoc' in attrs and 'comm' in attrs:
                theory[key] = 'AC'
            elif 'assoc' in attrs:
                theory[key] = 'A'
            elif 'comm' in attrs:
                theory[key] = 'C'
            for at in attrs:
                if at.startswith('strat:'):
                    nums = [int(x) for x in at[6:].split(',')]
                    mu = sorted({x for x in nums if x != 0})
                    strat[key] = mu
                    if nums[-1] != 0:
                        note('strat (%s) of %s does not end with 0; CSR rewrites at the root anyway'
                             % (' '.join(map(str, nums)), key[0]))
        if problems:
            raise Reject('; '.join(problems))

        if 'if_then_else_fi' in self.used_specials:
            X, Y = ('V', ('X', 'Universal')), ('V', ('Y', 'Universal'))
            for b, r in (('true', X), ('false', Y)):
                stmts.append(('eq', ('F', 'if_then_else_fi', 3, [('F', b, 0, []), X, Y]), r, []))
            note('added the two rules of the built-in if_then_else_fi')
            if strat:
                strat[('if_then_else_fi', 3)] = [1]

        conditional = any(st[3] for st in stmts)
        unravel = conditional and (a.unravel or theory or strat or a.innermost)
        if a.innermost and strat:
            raise Reject('--innermost with strat attributes (MU-TERM takes one strategy)')

        # Defined symbols, for the a = b conditions.
        defined = {(st[1][1], st[1][2]) for st in stmts if st[1][0] == 'F'}

        def is_ctor_term(t):
            return not (syms_of(t, set()) & defined)

        crules = []     # (lhs, rhs, [(s, t)]) oriented conditions
        fresh = [0]
        for kind, l, r, conds in stmts:
            oc = []
            for c in conds:
                op, x, y = c
                if op == ':=':
                    oc.append((y, x))
                elif op == '=>':
                    oc.append((x, y))
                else:
                    if is_ctor_term(y):
                        oc.append((x, y))
                    elif is_ctor_term(x):
                        oc.append((y, x))
                    else:
                        fresh[0] += 1
                        z = ('V', ('Z%d' % fresh[0], 'fresh'))
                        oc.append((x, z))
                        oc.append((y, z))
            crules.append((l, r, oc))

        n_cond = sum(1 for c in crules if c[2])
        if unravel:
            why = ('--unravel' if a.unravel else
                   'MU-TERM ignores conditions together with %s'
                   % ('a theory' if theory else 'a strategy'))
            out = []
            k = 0
            for l, r, oc in crules:
                if not oc:
                    out.append((l, r, []))
                    continue
                k += 1
                xs = vars_of(l, [])
                prev = l
                for i, (s, t) in enumerate(oc):
                    u = 'U%d_%d' % (k, i + 1)
                    args = [s] + [('V', v) for v in xs]
                    self.ops[(u, len(args))] = set()
                    if strat:
                        strat[(u, len(args))] = [1]
                    out.append((prev, ('F', u, len(args), args), []))
                    for v in vars_of(t, []):
                        if v not in xs:
                            xs.append(v)
                    prev = ('F', u, len(args), [t] + [('V', v) for v in xs[:len(args) - 1]])
                out.append((prev, r, []))
            crules = out
            note('unraveled %d conditional rules (%s)' % (k, why))
        elif n_cond:
            note('%d conditional rules, (CONDITIONTYPE ORIENTED)' % n_cond)

        return self.emit(crules, theory, strat, conditional and not unravel)

    # ------------------------------------------------------------ output
    def emit(self, rules, theory, strat, conditional):
        used = set()
        for l, r, oc in rules:
            syms_of(l, used)
            syms_of(r, used)
            for s, t in oc:
                syms_of(s, used)
                syms_of(t, used)
        names = {}
        taken = set()
        renamed = []

        def sanitize(n):
            s = ''.join(ch if SAFE.fullmatch(ch) else 'u%d_' % ord(ch) for ch in n)
            if s in TPDB_KEYWORDS or not s:
                s = 'f' + s
            return s
        for key in sorted(used):
            n, ar = key
            s = sanitize(n)
            if len([x for x in self.arities.get(n, {ar}) | {ar}]) > 1 or \
                    len({k2[1] for k2 in used if k2[0] == n}) > 1:
                s = '%s_%d' % (s, ar)
            while s in taken:
                s += "'"
            taken.add(s)
            names[key] = s
            if s != n:
                renamed.append('%s/%d -> %s' % (n, ar, s))

        # Variables: per rule, name, or name_Sort if the name has several sorts.
        all_vars = set()

        def vname(v, multi):
            n, srt = v
            base = sanitize(n)
            if n in multi:
                base += '_' + sanitize(srt)
            if base in taken:
                base = 'v' + base
            return base

        lines = []
        for l, r, oc in rules:
            vs = vars_of(l, [])
            vars_of(r, vs)
            for s, t in oc:
                vars_of(s, vs)
                vars_of(t, vs)
            byname = {}
            for (n, srt) in vs:
                byname.setdefault(n, set()).add(srt)
            multi = {n for n, ss in byname.items() if len(ss) > 1}
            vmap = {v: vname(v, multi) for v in vs}
            all_vars.update(vmap.values())

            def pr(t):
                if t[0] == 'V':
                    return vmap[t[1]]
                n = names[(t[1], t[2])]
                if not t[3]:
                    return n
                return '%s(%s)' % (n, ','.join(pr(x) for x in t[3]))
            line = '  %s -> %s' % (pr(l), pr(r))
            if oc:
                line += ' | ' + ', '.join('%s -> %s' % (pr(s), pr(t)) for s, t in oc)
            lines.append(line)

        if renamed:
            note('renamed: ' + '; '.join(renamed))
        out = []
        if conditional:
            out.append('(CONDITIONTYPE ORIENTED)')
        out.append('(VAR %s)' % ' '.join(sorted(all_vars)))
        th = [(k, v) for k, v in sorted(theory.items()) if k in used]
        if th:
            out.append('(THEORY %s)' % ' '.join('(%s %s)' % (v, names[k]) for k, v in th))
            note('theory: ' + ', '.join('%s %s' % (v, k[0]) for k, v in th))
        st = [(k, v) for k, v in sorted(strat.items()) if k in used]
        if st:
            out.append('(STRATEGY CONTEXTSENSITIVE %s)'
                       % ' '.join('(%s)' % ' '.join([names[k]] + [str(i) for i in v])
                                  for k, v in st))
            note('replacement map from strat: ' + ', '.join(
                '%s {%s}' % (k[0], ','.join(map(str, v))) for k, v in st))
        elif self.args.innermost:
            out.append('(STRATEGY INNERMOST)')
        out.append('(RULES')
        out.extend(lines)
        out.append(')')
        nsorts = len(self.mod['sorts'])
        if self.mod['subs'] or nsorts > 1 or self.mod['mbs']:
            note('sorts erased (%d sorts, %d subsort pairs): a NO from MU-TERM is not '
                 'conclusive for the order-sorted module' % (nsorts, len(self.mod['subs'])))
        note('kept %d rules over %d symbols' % (len(rules), len(used)))
        return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('file')
    ap.add_argument('module')
    ap.add_argument('-o', '--output')
    ap.add_argument('--rules', action='store_true', help='also translate rl/crl')
    ap.add_argument('--unravel', action='store_true',
                    help='unravel conditional rules even when MU-TERM could take them')
    ap.add_argument('--innermost', action='store_true', help='(STRATEGY INNERMOST)')
    ap.add_argument('--maude', default=MAUDE)
    a = ap.parse_args()
    try:
        body = run_maude(a.maude, a.file, a.module)
    except (RuntimeError, OSError) as e:
        print('maude2muterm: error: %s' % e, file=sys.stderr)
        return 2
    mod = parse_dump(body)
    try:
        text = Converter(mod, a).convert()
    except Reject as e:
        for l in report_lines:
            print('maude2muterm: ' + l, file=sys.stderr)
        print('maude2muterm: REJECTED: %s' % e, file=sys.stderr)
        return 1
    if a.output:
        with open(a.output, 'w') as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    for l in report_lines:
        print('maude2muterm: ' + l, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
