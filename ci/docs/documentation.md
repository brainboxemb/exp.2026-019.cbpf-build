# Documentation generation

## Purpose

Generate a readable engineering site from the existing Markdown design documents and Python docstrings. Avoid duplicating class and method descriptions in hand-maintained reference pages.

The selected tools are MkDocs Material and mkdocstrings, using the versions evaluated in [EXP 018](https://github.com/brainboxemb/exp.2026-018.cbpf-documentation). The strict build fails on documentation warnings. The native command is run by the same executor used for software tasks.

```bash
python -m ci --scope docs --prepare
```

| Input | Output |
| --- | --- |
| ci/docs/ | Narrative, policy, verification notes |
| ci/ci_tools/ | CI API and object reference |
| src/ | Consuming library API |
| ci/mkdocs.yml | Site navigation and rendering configuration |

The generated HTML site is stored under the run's `documentation/` directory, with `docs-build.log`, task duration and exit code in the regular evidence. Documentation-only changes do not build or test software. In a full build documentation follows successful selected software tests. This slice does not yet publish Pages or import Sphinx-Needs and JUnit traceability; it validates the basic documentation build without additional infrastructure.
