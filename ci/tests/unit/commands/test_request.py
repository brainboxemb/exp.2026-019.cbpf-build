"""
---
kind: tests
component: request
purpose: Parse supported owner commands and reject malformed arguments.
tests: [ci/ci_tools/commands/request.py]
context:
  architecture: ci/docs/architecture/commands.md
---
"""

# Call the command parser directly with valid and invalid text. Verify the parsed
# values and report data; no application operation or external service is invoked.

import pytest

from ci.ci_tools.application.model import (
    AttemptArguments,
    CleanupArguments,
    CommandAction,
    JobArguments,
    JobMode,
    JobTarget,
    MergeArguments,
    ReleaseArguments,
)
from ci.ci_tools.commands.request import parse

REV = "a" * 40


@pytest.mark.parametrize(
    "body",
    [
        "/ci shell ls",
        "/ci cleanup --help",
        "/ci cleanup branch -- feature/a " + REV + " apply",
        "/ci job dev --reason=unexpected",
        "/ci cleanup apply; rm",
        "/ci build feature/x all",
        "/ci build store 0 1",
        "/ci build store 42 -1",
        "/ci run sync",
        "/ci build store 42 1 apply",
        f"/ci cleanup branch feature/a {REV} apply extra",
        "/ci cleanup branch feature/a short apply",
        f"/ci cleanup branch --flag {REV} apply",
        f"/ci cleanup branch feature/a;rm {REV} apply",
        f"/ci cleanup branch feature/a {REV} delete",
        "/ci build main all --repo other/repo",
        "/ci timing -1 1",
        "/ci cleanup preview\n/ci cleanup apply",
        f"/ci job main {REV} custom",
        f"/ci job main {REV} ci-pytest",
        f"/ci job dev {REV} custom docs",
        f"/ci job pr 1 {REV} path.yml",
        f"/ci job dev {REV} ci-pytest ci-pytest",
        f"/ci job dev {REV} docs PYTEST_SELECTION=ci/tests",
        f"/ci job dev {REV} ci-pytest PYTEST_SELECTION=ci/tests/../src",
        f"/ci job dev {REV} ci-pytest PYTEST_SELECTION=--help",
        "/ci job pr",
        "/ci job main custom",
        "/ci merge 0",
        f"/ci job pr 0 {REV}",
        f"/ci job other {REV}",
        "/ci merge 1 apply",
        "/ci merge 1 preview",
        "/ci release publish 42 1 " + REV + " v0.1.0",
        "/ci release prepare 42 1 " + REV + " ../../path",
    ],
)
def test_invalid_commands(body):
    """Reject unsupported or malformed owner command syntax."""
    with pytest.raises(ValueError):
        parse(body)


@pytest.mark.parametrize("target", ["pr 1", "dev", "main"])
def test_optional_reason_does_not_change_selection(target):
    """sys04-06, commands-08: Parse the reason independently of the requested job."""
    original = parse(f"/ci job {target}")
    request = parse(f'/ci job {target} --reason "Verify | $(not shell)"')
    assert request.args == original.args
    assert request.reason == "Verify | $(not shell)"
    assert original.reason is None


def test_reason_option_preserves_literal_option_text():
    """commands-08: A quoted reason is data, even when it looks like an option."""
    request = parse('/ci job dev ci-pytest --reason "--help"')
    assert request.reason == "--help"
    assert request.args == ("dev", "ci-pytest")
    assert request.arguments.selection == "ci-pytest"


@pytest.mark.parametrize(
    "suffix",
    [
        "--reason",
        '--reason ""',
        "--reason --reason",
        '--reason "one" --reason "two"',
        "--reason more than one word",
        '--reason "unterminated',
        '--reason "one" --help',
        '--reason "line\nbreak"',
    ],
)
def test_invalid_reason(suffix):
    """commands-08: Refuse malformed reasons without changing other command syntax."""
    with pytest.raises(ValueError):
        parse(f"/ci job dev {suffix}")
    with pytest.raises(ValueError):
        parse('/ci cleanup preview --reason "not a job"')


@pytest.mark.parametrize(
    "command,expected",
    [
        ("/ci merge 1", MergeArguments(1, None, False)),
        ("/ci merge 1 check", MergeArguments(1, None, True)),
        (f"/ci merge 1 {REV} preview", MergeArguments(1, REV, True)),
        (f"/ci merge 1 {REV} apply", MergeArguments(1, REV, False)),
        ("/ci job pr 1", JobArguments(JobTarget.PR, 1, None, JobMode.STANDARD, None)),
        ("/ci job dev", JobArguments(JobTarget.DEV, None, None, JobMode.STANDARD, None)),
        ("/ci job main", JobArguments(JobTarget.MAIN, None, None, JobMode.STANDARD, None)),
        ("/ci job pr 1 custom", JobArguments(JobTarget.PR, 1, None, JobMode.CUSTOM, None)),
        (
            "/ci job dev ci-pytest context",
            JobArguments(JobTarget.DEV, None, None, JobMode.SELECTION, "ci-pytest context"),
        ),
        (f"/ci job pr 1 {REV}", JobArguments(JobTarget.PR, 1, REV, JobMode.STANDARD, None)),
        (f"/ci job dev {REV}", JobArguments(JobTarget.DEV, None, REV, JobMode.STANDARD, None)),
        (f"/ci job main {REV}", JobArguments(JobTarget.MAIN, None, REV, JobMode.STANDARD, None)),
        (
            f"/ci job pr 42 {REV} custom",
            JobArguments(JobTarget.PR, 42, REV, JobMode.CUSTOM, None),
        ),
        (f"/ci job dev {REV} custom", JobArguments(JobTarget.DEV, None, REV, JobMode.CUSTOM, None)),
        (
            "/ci job dev ci-pytest PYTEST_SELECTION=ci/tests",
            JobArguments(
                JobTarget.DEV, None, None, JobMode.SELECTION, "ci-pytest PYTEST_SELECTION=ci/tests"
            ),
        ),
        ("/ci cleanup preview", CleanupArguments(False, None)),
        ("/ci cleanup apply", CleanupArguments(True, None)),
        (
            f"/ci cleanup branch feature/a {REV} preview",
            CleanupArguments(False, ("feature/a", REV)),
        ),
        (f"/ci cleanup branch feature/a {REV} apply", CleanupArguments(True, ("feature/a", REV))),
        ("/ci build store 42 1", AttemptArguments(42, 1)),
        ("/ci publish 42 1", AttemptArguments(42, 1)),
        ("/ci timing 42 1", AttemptArguments(42, 1)),
        (
            f"/ci release prepare 42 1 {REV} v0.1.0",
            ReleaseArguments(AttemptArguments(42, 1), REV, "v0.1.0", False),
        ),
        (
            f"/ci release draft 42 1 {REV} v1.0.0",
            ReleaseArguments(AttemptArguments(42, 1), REV, "v1.0.0", True),
        ),
    ],
)
def test_typed_command_arguments_and_report(command, expected):
    """commands-03, commands-05, commands-07: Check parsed arguments and saved command fields."""
    request = parse(command)
    assert request.arguments == expected
    assert request.action is CommandAction(command.split()[1])
    assert request.to_report() == {
        "action": command.split()[1],
        "args": tuple(command.split()[2:]),
        "reason": None,
    }
