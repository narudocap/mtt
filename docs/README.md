# MTT 2.0 user documentation

Sphinx sources (MyST Markdown, Read the Docs theme). Build with `./build.sh`
(it creates `.venv` with `requirements.txt` the first time) and open
`_build/html/index.html`. Links to the repository's files use the role
`{src}` (`conf.py`, `extlinks`).

The pages are published on GitHub Pages, <https://narudocap.github.io/mtt/>,
by `.github/workflows/docs.yml` on each push to `main` that changes `docs/`
(or by hand, from the Actions tab). The workflow builds with `-W` (a warning
fails it), and runs only while the repository is public; Pages must be
enabled once, in Settings > Pages > Source: GitHub Actions.
