#!/usr/bin/env python3
"""trs2xtc.py FILE: a TPDB problem in the old text format, as MTT writes it
(VAR, THEORY, STRATEGY, RULES, conditions included), in XTC, the TPDB's XML
format, on stdout. NaTT reads XTC (and no text format); AProVE reads it too.
Every function symbol is declared in the signature with its arity, and with
its theory (AC, A, C) when it has one."""
import re, sys
from xml.sax.saxutils import escape

def tokens(s):
    return re.findall(r'\(|\)|,|->|==|\||[^\s(),]+', s)

def sections(text):
    toks = tokens(text); i = 0; out = []
    while i < len(toks):
        assert toks[i] == '(', toks[i:i+5]
        name = toks[i+1]; depth = 1; j = i + 2; body = []
        while depth:
            t = toks[j]
            depth += (t == '(') - (t == ')')
            if depth: body.append(t)
            j += 1
        out.append((name, body)); i = j
    return out

def parse_term(ts, k):
    f = ts[k]; k += 1
    if k < len(ts) and ts[k] == '(':
        k += 1; args = []
        if ts[k] == ')':
            return (f, args), k + 1
        while True:
            a, k = parse_term(ts, k); args.append(a)
            if ts[k] == ',': k += 1; continue
            assert ts[k] == ')'; return (f, args), k + 1
    return (f, None), k

def xml(t, ind):
    f, args = t; p = '  ' * ind
    if not args:
        return '%s<sym>%s</sym>\n' % (p, escape(f))
    return '%s<app>\n%s<sym>%s</sym>\n%s%s</app>\n' % (p, p + '  ', escape(f), ''.join(xml(a, ind + 1) for a in args), p)

def arities(t, vs, acc):
    f, args = t
    if f not in vs:
        acc.setdefault(f, len(args or []))
    for a in args or []:
        arities(a, vs, acc)

def term(x, vs):
    f, args = x
    if f in vs and not args:
        return '<var>%s</var>' % escape(f)
    return '<funapp><name>%s</name>%s</funapp>' % (escape(f), ''.join('<arg>%s</arg>' % term(a, vs) for a in args or []))

def main(text):
    vs, ths, rules, strat = set(), {}, [], 'FULL'
    for name, body in sections(text):
        if name == 'VAR': vs |= set(body)
        elif name == 'THEORY':
            k = 0
            while k < len(body):
                th = body[k+1]; k += 2
                while body[k] != ')': ths[body[k]] = th; k += 1
                k += 1
        elif name == 'STRATEGY': strat = body[0]
        elif name == 'RULES':
            k = 0
            while k < len(body):
                l, k = parse_term(body, k); assert body[k] == '->'
                r, k = parse_term(body, k + 1); conds = []
                if k < len(body) and body[k] == '|':
                    k += 1
                    while True:
                        a, k = parse_term(body, k); assert body[k] in ('==', '->'), body[k]
                        b, k = parse_term(body, k + 1); conds.append((a, b))
                        if k < len(body) and body[k] == ',': k += 1; continue
                        break
                rules.append((l, r, conds))
    ar = {}
    for l, r, cs in rules:
        for x in [l, r] + [y for c in cs for y in c]: arities(x, vs, ar)
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<problem type="termination"><trs><rules>']
    for l, r, cs in rules:
        c = ''.join('<condition><lhs>%s</lhs><rhs>%s</rhs></condition>' % (term(a, vs), term(b, vs)) for a, b in cs)
        out.append('<rule><lhs>%s</lhs><rhs>%s</rhs>%s</rule>' % (term(l, vs), term(r, vs), '<conditions>%s</conditions>' % c if c else ''))
    out.append('</rules><signature>')
    for f, n in sorted(ar.items()):
        out.append('<funcsym><name>%s</name><arity>%d</arity>%s</funcsym>' % (escape(f), n, '<theory>%s</theory>' % ths[f] if f in ths else ''))
    out.append('</signature></trs><strategy>%s</strategy></problem>' % strat)
    return '\n'.join(out) + '\n'

sys.stdout.write(main(open(sys.argv[1]).read()))
