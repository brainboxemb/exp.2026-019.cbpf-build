"""
---
kind: test_support
component: integration
purpose: Supply an isolated repository, native runner and GitHub CLI responses for command scenarios.
subject: ci/tests
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the production CLI and application with real temporary Git repositories.
# Only external GitHub CLI calls and the Woodpecker runner are substituted.
# An unregistered external command fails the test rather than contacting GitHub.

import json
import os
import subprocess
from contextlib import ExitStack, chdir, contextmanager
from unittest.mock import patch

from ci.ci_tools.cli import main
from ci.ci_tools.execution import job
from ci.tests.support.mock_github import MockGitHub
from ci.tests.support.mock_woodpecker import MockWoodpecker


class MockCI:
    """One independent CI environment with a checkout and a local bare remote.

    Register the expected gh arguments and their responses using expect_gh().
    submit() supplies an owner comment event and reads the actual command report.
    Git uses file transport only; the native runner writes controlled result files.
    """

    repository = "owner/repo"

    def __init__(self, root, stack, pr_workflow):
        self.root = root
        self.checkout = root / "source"
        self.remote = root / "remote.git"
        self.next_run = 100
        self._run = subprocess.run
        self.github = MockGitHub(root, self.repository, self._run)
        self.woodpecker = MockWoodpecker(self.checkout)
        stack.enter_context(chdir(root))
        for key in list(os.environ):
            if key.startswith(("GITHUB_", "RUNNER_", "CI_SOURCE_", "CI_BUILD_")) or key in (
                "PR_HEAD_SHA",
                "BUILD_OUTCOME",
                "COMMAND_REVISION",
                "PUBLICATION_REVISION",
                "GIT_CONFIG_COUNT",
                "GIT_CONFIG_PARAMETERS",
            ):
                os.environ.pop(key, None)
        config = root / "gitconfig"
        config.write_text(
            f'[url "{self.remote.as_uri()}"]\n'
            f"    insteadOf = https://github.com/{self.repository}.git\n"
        )
        os.environ["GIT_CONFIG_GLOBAL"] = str(config)
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        os.environ["GIT_ALLOW_PROTOCOL"] = "file"
        self.git(root, "init", "--bare", str(self.remote))
        self.checkout.mkdir()
        self.git(self.checkout, "init", "-b", "dev")
        self.git(self.checkout, "config", "user.name", "Integration test")
        self.git(self.checkout, "config", "user.email", "test@example.invalid")
        for name in ("ci-pytest", "other", "packages"):
            self.write(f".woodpecker/{name}.yml", "skip_clone: true\nsteps: []\n")
        for target in ("pr", "dev", "main"):
            workflows = {"main": "ci-pytest, packages", "pr": pr_workflow, "dev": "ci-pytest"}[
                target
            ]
            self.write(f".ci/{target}.yml", f"workflows: [{workflows}]\nparameters: {{}}\n")
        for target in ("pr", "dev"):
            self.write(f"job.{target}.yml", "workflows: [other]\nparameters: {}\n")
        self.write(".gitignore", "build/\n")
        self.write("example.py", '"""Example module."""\n')
        self.git(self.checkout, "add", ".")
        self.git(self.checkout, "commit", "-m", "Integration source")
        self.revision = self.git(self.checkout, "rev-parse", "HEAD")
        for name in ("main", "dev", "topic"):
            self.git(self.checkout, "push", str(self.remote), f"HEAD:refs/heads/{name}")
        # The hosted command handler runs in a checked-out Git repository.
        stack.enter_context(chdir(self.checkout))
        stack.enter_context(patch.object(subprocess, "run", self.github.run_external))
        stack.enter_context(patch.object(job, "run_process", self.woodpecker.run_native))

    def write(self, name, content):
        """Write a file relative to the temporary source checkout."""
        path = self.checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def git(self, root, *args):
        """Run real Git in the given local directory and return standard output."""
        return self._run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True
        ).stdout.strip()

    def checkout_ref(self, branch):
        """Check out the current commit of a simulated remote branch."""
        self.git(self.checkout, "fetch", str(self.remote), f"refs/heads/{branch}")
        self.git(self.checkout, "checkout", "--detach", "FETCH_HEAD")

    def advance_branch(self, branch):
        """Create a distinct commit on one local remote branch."""
        self.checkout_ref(branch)
        previous = self.git(self.checkout, "rev-parse", "HEAD")
        self.write("source-revision.txt", f"{branch} after {previous}\n")
        self.git(self.checkout, "add", "source-revision.txt")
        self.git(self.checkout, "commit", "-m", f"Advance {branch}")
        self.git(self.checkout, "push", str(self.remote), f"HEAD:refs/heads/{branch}")
        return self.git(self.checkout, "rev-parse", "HEAD")

    def refs(self):
        """List the current refs and commit SHAs in the local bare remote."""
        return self.git(self.remote, "for-each-ref", "--format=%(refname:short) %(objectname)")

    @property
    def gh_calls(self):
        """Return the GitHub CLI requests made by the application."""
        return self.github.gh_calls

    @property
    def native_calls(self):
        """Return the Woodpecker invocations made by the job adapter."""
        return self.woodpecker.native_calls

    @property
    def native_exit(self):
        """Return the exit code used by the simulated native runner."""
        return self.woodpecker.native_exit

    @native_exit.setter
    def native_exit(self, code):
        self.woodpecker.native_exit = code

    def expect_gh(self, *args, response=None):
        """Register a simulated external GitHub CLI response."""
        self.github.expect_gh(*args, response=response)

    def expect_missing_artifact(self, group, *, run=42, attempt=1):
        """Register a missing artifact for the requested run and attempt."""
        self.github.expect_missing_artifact(group, run=run, attempt=attempt)

    def expect_legacy_download(self, source, *, run=42, attempt=1):
        """Register a combined artifact retained by an older workflow."""
        self.github.expect_legacy_download(source, run=run, attempt=attempt)

    def expect_dispatch(self, workflow, ref, inputs):
        """Register the exact expected workflow dispatch request."""
        return self.github.expect_dispatch(workflow, ref, inputs)

    def origin(self, command, *, reason=None, application=None):
        """Describe the expected request metadata for an owner comment."""
        return {
            "trigger": "issue_comment",
            "requested_by": "owner",
            "application": application,
            "command": command,
            "reason": reason,
            "source": f"https://github.com/{self.repository}/issues/1#issuecomment-42",
        }

    def submit(self, command, *, status="success", authorized=True, reply=True, application=None):
        """Invoke python -m ci's main function with a simulated owner comment."""
        actor = {"id": 42 if authorized else 7, "type": "User", "login": "owner"}
        event = {
            "repository": {"full_name": self.repository, "owner": {"id": 42, "type": "User"}},
            "sender": actor,
            "action": "created",
            "comment": {"body": command, "user": actor, "html_url": self.origin(command)["source"]},
            "issue": {"number": 1},
        }
        if application is not None:
            event["comment"]["performed_via_github_app"] = {"name": application}
        run = self.next_run
        self.next_run += 1
        path = self.root / "event.json"
        path.write_text(json.dumps(event))
        for key, value in {
            "GITHUB_EVENT_PATH": str(path),
            "GITHUB_EVENT_NAME": "issue_comment",
            "GITHUB_RUN_ID": str(run),
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_REPOSITORY": self.repository,
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_REF": "refs/heads/main",
            "COMMAND_REVISION": "c" * 40,
        }.items():
            os.environ[key] = value
        if reply:
            url = f"https://github.com/{self.repository}/actions/runs/{run}"
            for outcome in ("success", "failed"):
                body = f"CI command {outcome}. [Run and command evidence]({url})."
                self.expect_gh(
                    "api",
                    "--method",
                    "POST",
                    f"repos/{self.repository}/issues/1/comments",
                    "-f",
                    f"body={body}",
                )
        exit_code = main(["remote"])
        report = json.loads((self.checkout / f"build/commands/{run}-1/command.json").read_text())
        assert exit_code == int(status != "success"), report
        assert report["status"] == status, report
        if reply:
            assert (
                self.gh_calls[-1][-1]
                == f"body=CI command {status}. [Run and command evidence]({url})."
            )
        assert report["handler_revision"] == "c" * 40
        return report

    def completed_run(self, run=42, branch="dev"):
        """Construct the GitHub response for a completed run at the fixture revision."""
        return {
            "id": run,
            "run_number": run,
            "run_attempt": 1,
            "repository": {"full_name": self.repository},
            "head_repository": {"full_name": self.repository},
            "head_sha": self.revision,
            "head_branch": branch,
            "path": ".github/workflows/ci.yml",
            "event": "workflow_dispatch",
            "status": "completed",
            "conclusion": "success",
            "run_started_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:00:20Z",
            "html_url": f"https://github.com/{self.repository}/actions/runs/{run}",
        }

    def build(
        self,
        *,
        run=42,
        branch="dev",
        pr=None,
        request=".ci/dev.yml",
        selection=None,
        expected_exit=None,
        expected_revision=None,
        dispatch_inputs=None,
    ):
        """Run the local job CLI using the simulated workflow event and checkout."""
        event_path = self.root / f"workflow-{run}.json"
        event_path.write_text(json.dumps({"inputs": dispatch_inputs or {}}))
        for key, value in {
            "GITHUB_EVENT_PATH": str(event_path),
            "GITHUB_ACTOR": "github-actions[bot]",
            "GITHUB_REPOSITORY": self.repository,
            "GITHUB_RUN_ID": str(run),
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF": f"refs/heads/{branch}",
        }.items():
            os.environ[key] = value
        output = self.root / f"job-{run}"
        args = [
            "job",
            "--root",
            str(self.checkout),
            "--output",
            str(output),
            "--expected-revision",
            expected_revision or self.revision,
        ]
        if pr is not None:
            args.extend(("--pr", str(pr)))
        args.extend(("--selection", selection) if selection is not None else ("--request", request))
        exit_code = main(args)
        expected = self.native_exit if expected_exit is None else expected_exit
        assert exit_code == expected, (output / "job.json").read_text()
        return output

    def build_dispatched(self, dispatch, *, run=42, expected_exit=None):
        """Simulate a hosted checkout and run using the actual dispatched inputs.

        The branch may have advanced since the request. Pass its requested SHA
        to the real CLI so the job can refuse a changed checkout.
        """
        assert dispatch[:3] == ("workflow", "run", "ci.yml")
        inputs = dict(
            dispatch[i + 1].split("=", 1) for i, arg in enumerate(dispatch) if arg == "-f"
        )
        branch = inputs.get("source_branch", "main")
        pr = int(inputs["pr"]) if inputs.get("pr") else None
        mode = inputs["target"]
        request = {
            "job": ".ci/pr.yml" if pr else ".ci/dev.yml",
            "main": ".ci/main.yml",
            "custom": "job.pr.yml" if pr else "job.dev.yml",
            "selection": None,
        }[mode]
        self.checkout_ref(branch)
        return self.build(
            run=run,
            branch=branch,
            pr=pr,
            request=request,
            selection=inputs.get("selection"),
            expected_exit=expected_exit,
            expected_revision=inputs["expected_revision"],
            dispatch_inputs=inputs,
        )

    def retain_artifacts(self, output, run=42):
        """Register ZIP artifacts for the retained output of this run."""
        return self.github.retain_artifacts(output, run=run)


@contextmanager
def mock_ci_environment(root, *, pr_workflow="ci-pytest"):
    """Provide a local CI environment and restore processes, cwd and environment on exit.

    Pytest and Behave use the same setup and external command simulation.
    """
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ))
        yield MockCI(root, stack, pr_workflow)
