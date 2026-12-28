"""Where MTT finds the programs it runs.

Each setting is taken from, in this order:
  1. the environment variable of the same name;
  2. the file mtt.env next to this one (KEY=VALUE lines, # comments; not in
     git: copy mtt.env.example and edit it);
  3. a default: the program on the PATH, or nothing (then the tool that needs
     it is not available, and mtt.py --check says so).

Settings:
  MAUDE         Maude with module transformers (the transformers, and the
                Maude sessions of mtt.py)
  JAVA          java, for AProVE
  APROVE_JAR    AProVE's aprove.jar
  YICES2        Yices 2's yices, which backends/yices1-shim/yices calls for
                AProVE
  MUTERM        MU-TERM's binary (Linux x86-64), run directly; without it,
                MU-TERM runs in Docker
  NATT          NaTT's binary (NaTT.exe of its build), run directly, with
                z3 on the PATH; without it, NaTT runs in Docker
  DOCKER        docker, for MU-TERM and NaTT when they are not installed
  MUTERM_IMAGE  MU-TERM's image (default raulgut/muterm-image:term-comp2025)
  NATT_IMAGE    NaTT's image (default natt:local, built with
                backends/natt-docker/build.sh)

Loading this module also puts the settings of mtt.env into os.environ (where
the variable is not set), so that the programs MTT starts see them too.
MAUDE_LIB is removed from os.environ: with it, Maude may load another
prelude, and the transformers fail.
"""
import os
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parent
ENV_FILE = ROOT / 'mtt.env'

DEFAULTS = {
    'MUTERM_IMAGE': 'raulgut/muterm-image:term-comp2025',
    'NATT_IMAGE': 'natt:local',
}
ON_PATH = {
    'MAUDE': ('maude',),
    'JAVA': ('java',),
    'YICES2': ('yices',),
    'MUTERM': ('muterm',),
    'NATT': ('NaTT', 'NaTT.exe'),
    'DOCKER': ('docker',),
}


def _read_file():
    out = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            key = key.strip()
            if key.startswith('export '):
                key = key[len('export '):].strip()
            value = os.path.expanduser(value.strip().strip('"').strip("'"))
            out[key] = value
    return out


_FILE = _read_file()
for _k, _v in _FILE.items():
    os.environ.setdefault(_k, _v)
os.environ.pop('MAUDE_LIB', None)


def which(name, exclude=None):
    """name on the PATH, leaving out the folder exclude (for the shim)."""
    path = os.environ.get('PATH', '')
    if exclude:
        ex = str(pathlib.Path(exclude).resolve())
        path = os.pathsep.join(p for p in path.split(os.pathsep)
                               if p and str(pathlib.Path(p).resolve()) != ex)
    return shutil.which(name, path=path)


def get(key):
    """The setting key, or None."""
    value = os.environ.get(key)
    if value:
        return value
    for name in ON_PATH.get(key, ()):
        found = which(name)
        if found:
            return found
    if key in ON_PATH:
        return None
    return DEFAULTS.get(key)


def maude():
    """The Maude to run, or an error that says how to set it."""
    m = get('MAUDE')
    if not m:
        raise RuntimeError('no Maude: set MAUDE (environment or mtt.env) to a Maude with '
                           'module transformers, or put it on the PATH as maude')
    return m
