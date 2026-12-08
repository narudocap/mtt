"""Loading a user's Maude file into a Maude session that must go on.

poly.py, se-rpo.py, termination.py and mtt.py load the user's file into a
Maude session and then give it more commands. A file that ends with quit
(or q), as many do, ends that session. Maude has no way to load a file
without obeying its quit, so loadable(file) gives a file with the same
effect up to that quit, and without it:

  - the file itself, when neither it nor any file it loads (load, sload, in)
    has a quit command;
  - otherwise a copy, in a temporary folder, cut at its first quit command
    (Maude would read nothing after it, in this file or in the files that
    loaded it); the files it loads are treated in the same way, and the
    paths of its load commands are made absolute (relative paths are
    relative to the folder of the file; a path not found there is left
    as it is, for Maude to look for in its library).

A command or module left unfinished at the end of a file is cut too: Maude
reports an unexpected end of file there, and quits.

Commands are recognized as Maude's top level does: comments (--- and ***,
also ---( ... )), strings and module bodies (fmod ... endfm, make ... endm,
view ... endv, ...; as for Maude, a module ends with its end keyword where
a statement may begin: after the period of a statement, outside
parentheses) are skipped, a command ends with a period that is the
last token of its line (load, cd, ... and quit at the end of their line;
`red t . quit` is one command, which never ends), and quit or q counts
only where a command begins: q may be an operator inside a module.
"""
import atexit
import os
import pathlib
import shutil
import tempfile

MODULE_START = {'fmod', 'mod', 'fth', 'th', 'smod', 'sth', 'omod', 'oth', 'view', 'make'}
MODULE_END = {'endfm', 'endm', 'endfth', 'endth', 'endsm', 'endsth', 'endom', 'endoth', 'endv', 'endo'}
LOADS = {'load', 'sload', 'in'}
LINE_COMMANDS = {'cd', 'pwd', 'ls', 'pushd', 'popd', 'eof'}
QUIT = {'quit', 'q', 'quit.', 'q.'}
SEPARATORS = set('()[]{},')

_work = None


def _workdir():
    global _work
    if _work is None:
        _work = tempfile.mkdtemp(prefix='mtt-load-')
        atexit.register(shutil.rmtree, _work, True)
    return _work


def _resolve(arg, folder):
    """The absolute file of a load argument, or None (left to Maude)."""
    p = os.path.expanduser(arg)
    if os.path.isabs(p):
        return p if os.path.isfile(p) else (p + '.maude' if os.path.isfile(p + '.maude') else None)
    for cand in (folder / p, folder / (p + '.maude')):
        if cand.is_file():
            return str(cand.resolve())
    return None


def _scan(path, cache):
    """(text to load, changed, quits) for the file path: the text up to its
    first quit, with absolute load paths; changed when it differs from the
    file in what Maude does (a quit here or in a file it loads)."""
    if path in cache:
        return cache[path]
    cache[path] = (None, False, False)            # a cycle of loads: left as it is
    text = pathlib.Path(path).read_text(errors='replace')
    folder = pathlib.Path(path).parent
    out, last = [], 0                             # pieces of the new text
    changed = quits = False
    n, i = len(text), 0
    depth, at_start, line_cmd, ending = 0, True, False, False
    cmd = 0                                       # where the current command began
    parens = 0                                    # ( ) inside a module
    after_period = False                          # a statement may begin here
    making = False                                # make ... endm
    while i < n:
        c = text[i]
        if c == '\n':
            if line_cmd or ending:
                line_cmd, ending, at_start = False, False, True
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if text.startswith(('---', '***'), i):
            if text.startswith('(', i + 3):       # ---( ... ): up to the matching )
                k, level = i + 4, 1
                while k < n and level:
                    level += {'(': 1, ')': -1}.get(text[k], 0)
                    k += 1
                i = k
            else:
                k = text.find('\n', i)
                i = n if k < 0 else k
            continue
        if c == '"':
            k = i + 1
            while k < n and text[k] != '"' and text[k] != '\n':
                k += 2 if text[k] == '\\' else 1
            i = k + 1
            continue
        start = i
        if c in SEPARATORS:
            tok, i = c, i + 1
        else:
            while i < n and not text[i].isspace() and text[i] not in SEPARATORS and text[i] != '"':
                # a backquote makes the next character part of the token: '`( is one token
                i += 2 if text[i] == '`' and i + 1 < n and not text[i + 1].isspace() else 1
            tok = text[start:i]
        if line_cmd:
            continue
        ending = False
        if depth:
            # the end keyword of the module only where a statement may begin:
            # after the period of the previous statement (or the header),
            # outside parentheses; elsewhere it is part of a statement (a
            # module written as a term, fmod H is ... endfm, at the metalevel,
            # or an operator named so)
            if tok == '(':
                parens += 1
            elif tok == ')':
                parens = max(0, parens - 1)
            elif tok in MODULE_END and parens == 0 and (after_period or making):
                depth, parens, at_start = 0, 0, True
                continue
            after_period = parens == 0 and (tok == '.' or (len(tok) > 1 and tok.endswith('.')) or tok == 'is')
            continue
        if at_start:
            cmd = start
            if tok in QUIT:
                out.append(text[last:start])
                last = n
                changed = quits = True
                break
            if tok in LOADS:
                k = text.find('\n', i)
                k = n if k < 0 else k
                arg = text[i:k].strip()
                target = _resolve(arg, folder) if arg else None
                if target:
                    sub_text, sub_changed, sub_quits = _scan(target, cache)
                    new = _write(target, sub_text) if sub_changed else target
                    out.append(text[last:i] + ' ' + new)
                    last = k
                    changed = changed or sub_changed
                    if sub_quits:                 # Maude stops there
                        quits = True
                        out.append('\n')
                        last = n
                        break
                i, at_start = k, True
                continue
            if tok in LINE_COMMANDS:
                line_cmd, at_start = True, False
                continue
            if tok in MODULE_START:
                depth, at_start, after_period, making = 1, False, False, tok == 'make'
                continue
            at_start = False
        # a command ends with a period that is the last token of its line
        ending = tok == '.' or (len(tok) > 1 and tok.endswith('.'))
    if last < n and not (at_start or ending or line_cmd):
        # a command (or module) that does not end before the end of the
        # file: Maude reports an unexpected end of file and quits
        out.append(text[last:cmd])
        last = n
        changed = quits = True
    out.append(text[last:])
    result = (''.join(out), changed, quits)
    cache[path] = result
    return result


def _write(path, text):
    """A copy of the file path with text, keeping its name."""
    d = tempfile.mkdtemp(dir=_workdir())
    out = pathlib.Path(d) / pathlib.Path(path).name
    out.write_text(text)
    return str(out)


def loadable(file):
    """The file to load in place of file (see the module docstring)."""
    path = str(pathlib.Path(file).resolve())
    text, changed, _ = _scan(path, {})
    return _write(path, text) if changed else path
