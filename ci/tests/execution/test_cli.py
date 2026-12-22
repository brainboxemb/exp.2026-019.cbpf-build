"""Exercise the actual CLI with stubbed external process boundaries.

---
kind: tests
component: cli
purpose: "Exercise the actual CLI with stubbed external process boundaries."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/cli.yml
---
"""

import json
from types import SimpleNamespace
from unittest.mock import patch

from ci.ci_tools.cli import build_main


def invoke(tmp_path, scope, *extra):
    output = tmp_path / "run"
    code = build_main(["--root", str(tmp_path), "--output", str(output),
                       "--scope", scope, "--prepare", *extra])
    return code, json.loads((output / "run.json").read_text())


def test_empty_plan_skips_preparation_and_processes(tmp_path):
    with patch("ci.ci_tools.cli.subprocess.run", return_value=SimpleNamespace(stdout="rev\n")), \
         patch("ci.ci_tools.cli.prepare") as prepare, \
         patch("ci.ci_tools.adapters.process.SubprocessRunner.run") as run:
        code, report = invoke(tmp_path, "changed", "--changed", "README.md")
    assert code == 0
    assert report["plan"]["tasks"] == []
    assert report["timing_s"]["setup"] == 0
    prepare.assert_not_called()
    run.assert_not_called()


def test_setup_failure_retains_blocked_tasks(tmp_path):
    with patch("ci.ci_tools.cli.subprocess.run", return_value=SimpleNamespace(stdout="rev\n")), \
         patch("ci.ci_tools.cli.prepare", return_value=7) as prepare, \
         patch("ci.ci_tools.adapters.process.SubprocessRunner.run") as run:
        code, report = invoke(tmp_path, "library")
    assert code == 1
    assert report["passed"] is False
    assert [r["status"] for r in report["results"]] == ["blocked", "blocked"]
    assert report["timing_s"]["setup"] >= 0
    prepare.assert_called_once()
    run.assert_not_called()


def test_nonempty_plan_prepares_once_then_runs(tmp_path):
    with patch("ci.ci_tools.cli.subprocess.run", return_value=SimpleNamespace(stdout="rev\n")), \
         patch("ci.ci_tools.cli.prepare", return_value=0) as prepare, \
         patch("ci.ci_tools.adapters.process.SubprocessRunner.run", return_value=0) as run:
        code, report = invoke(tmp_path, "library")
    assert code == 0
    assert report["passed"] is True
    assert [r["status"] for r in report["results"]] == ["passed", "passed"]
    prepare.assert_called_once()
    assert run.call_count == 2


def test_docs_only_prepares_documentation_tools(tmp_path):
    with patch("ci.ci_tools.cli.subprocess.run", return_value=SimpleNamespace(stdout="rev\n")), \
         patch("ci.ci_tools.cli.prepare", return_value=0) as prepare, \
         patch("ci.ci_tools.adapters.process.SubprocessRunner.run", return_value=0) as run:
        code, report = invoke(tmp_path, "docs")
    assert code == 0
    assert report["plan"]["tasks"] == ["docs-build"]
    prepare.assert_called_once_with(tmp_path, tmp_path / "run", software=False, docs=True)
    assert run.call_args.args[0].value == "docs-build"
    assert run.call_count == 1
