# Sphinx configuration of the MTT 2.0 documentation.
project = 'MTT 2.0'
author = 'Francisco Durán'
copyright = '2026, Francisco Durán'
release = '2.0'

extensions = ['myst_parser', 'sphinx.ext.extlinks']
source_suffix = {'.md': 'markdown'}
myst_enable_extensions = ['colon_fence', 'deflist']
exclude_patterns = ['_build', '.venv', 'README.md']

# Links to the files of the repository (examples, sources).
REPO = 'https://github.com/narudocap/mtt/blob/main/'
extlinks = {'src': (REPO + '%s', '%s')}

html_theme = 'sphinx_rtd_theme'
html_title = 'MTT 2.0'
html_theme_options = {'navigation_depth': 3}
pygments_style = 'sphinx'

# Anchors for headings, so that links like page.md#heading work.
myst_heading_anchors = 3

# A small Pygments lexer for Maude code blocks (```maude).
from pygments.lexer import RegexLexer, words
from pygments.token import Comment, Keyword, Name, Operator, Punctuation, String, Text, Number


class MaudeLexer(RegexLexer):
    name = 'Maude'
    aliases = ['maude']
    tokens = {'root': [
        (r'\s+', Text),
        (r'(----|\*\*\*).*?$', Comment.Single),
        (words(('fmod', 'endfm', 'mod', 'endm', 'fth', 'endfth', 'th', 'endth', 'view', 'endv',
                'is', 'sort', 'sorts', 'subsort', 'subsorts', 'op', 'ops', 'var', 'vars',
                'eq', 'ceq', 'rl', 'crl', 'mb', 'cmb', 'if', 'pr', 'protecting', 'inc',
                'including', 'ex', 'extending', 'make', 'load', 'sload', 'show', 'all',
                'set', 'include', 'off', 'on', 'red', 'reduce', 'rew', 'quit'), suffix=r'\b'),
         Keyword),
        (r'\[[^\]\n]*\]', Name.Attribute),
        (r'"[^"\n]*"', String),
        (r'\b\d+\b', Number),
        (r'(->|=>|:=|=|:|<|/\\)', Operator),
        (r'[(),.]', Punctuation),
        (r'[^\s(),.]+', Name),
    ]}


def setup(app):
    app.add_lexer('maude', MaudeLexer)
