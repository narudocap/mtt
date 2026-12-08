"""Where MTT finds the programs it runs.

Each setting is taken from, in this order:
  1. the environment variable of the same name;
  2. the file mtt.env next to this one (KEY=VALUE lines, # comments; not in
     git: copy mtt.env.example and edit it);
  3. a default: the program on the PATH, or nothing (then the tool that needs
     it is not available, and mtt.py --check says so).

Settings:
  MAUDE         Maude with module transformers (RPO, the transformers, and
                the module side of poly.py, se-rpo.py and termination.py)
  MAUDE_SE      Maude with module transformers and Maude-SE (SE-RPO[M],
                POLY[M] in Maude; only for run-tests.sh --se and the examples)
  MTT_PYTHON    the Python that has maude-se (z3): poly.py, se-rpo.py;
                default poly/.venv/bin/python when it exists
  JAVA          java, for AProVE
  APROVE_JAR    AProVE's aprove.jar
  YICES2        Yices 2's yices, which backends/yices1-shim/yices calls for
                AProVE
  DOCKER        docker, for MU-TERM
  MUTERM_IMAGE  MU-TERM's image (default raulgut/muterm-image:term-comp2025)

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
}
ON_PATH = {
    'MAUDE': 'maude',
    'JAVA': 'java',
    'YICES2': 'yices',
    'DOCKER': 'docker',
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
    if key == 'MTT_PYTHON':
        venv = ROOT / 'poly' / '.venv' / 'bin' / 'python'
        return str(venv) if venv.exists() else None
    if key in ON_PATH:
        return which(ON_PATH[key])
    return DEFAULTS.get(key)


def maude():
    """The Maude to run, or an error that says how to set it."""
    m = get('MAUDE')
    if not m:
        raise RuntimeError('no Maude: set MAUDE (environment or mtt.env) to a Maude with '
                           'module transformers, or put it on the PATH as maude')
    return m
