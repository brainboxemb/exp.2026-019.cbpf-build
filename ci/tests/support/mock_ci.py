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
import shutil
import subprocess
from contextlib import ExitStack, chdir, contextmanager
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from ci.ci_tools.cli import main
from ci.ci_tools.execution import job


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
        self.responses = {}
        self.legacy_downloads = {}
        self.next_artifact = 1
        self.gh_calls = []
        self.native_calls = []
        self.native_exit = 0
        self.next_run = 100
        self._run = subprocess.run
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
        stack.enter_context(patch.object(subprocess, "run", self.run_external))
        stack.enter_context(patch.object(job, "run_process", self.run_native))

    def write(self, name, content):
        path = self.checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def git(self, root, *args):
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
        return self.git(self.remote, "for-each-ref", "--format=%(refname:short) %(objectname)")

    def expect_gh(self, *args, response=None):
        """Register an exact external command and its response or response function."""
        self.responses[args] = response

    def expect_missing_artifact(self, group, *, run=42, attempt=1):
        """Return an empty GitHub artifact list for this exact run and group."""
        name = f"build-{group}-{run}-{attempt}"
        self.expect_gh(
            "api",
            f"repos/{self.repository}/actions/runs/{run}/artifacts?name={name}&per_page=100",
            response={"total_count": 0, "artifacts": []},
        )

    def expect_legacy_download(self, source, *, run=42, attempt=1):
        """Supply a retained combined artifact to the old gh run download command."""
        name = f"build-evidence-{run}-{attempt}"
        prefix = (
            "run", "download", str(run), "--repo", self.repository, "--name", name, "--dir"
        )
        self.legacy_downloads[prefix] = source
        self.expect_missing_artifact("report", run=run, attempt=attempt)

    def run_external(self, args, **kwargs):
        """Execute local Git or return a registered GitHub CLI response."""
        if args[0] == "git":
            return self._run(args, **kwargs)
        if args[0] == "gh" and tuple(args[1:-1]) in self.legacy_downloads:
            self.gh_calls.append(tuple(args[1:]))
            source = self.legacy_downloads[tuple(args[1:-1])]
            shutil.copytree(source, Path(args[-1]), dirs_exist_ok=True)
            return subprocess.CompletedProcess(args, 0, "", "")
        if args[0] != "gh" or tuple(args[1:]) not in self.responses:
            raise AssertionError(f"Unexpected external command: {args!r}")
        self.gh_calls.append(tuple(args[1:]))
        response = self.responses[tuple(args[1:])]
        if callable(response):
            response = response()
        payload = response if isinstance(response, bytes) else json.dumps(response).encode()
        if hasattr(kwargs.get("stdout"), "write"):
            kwargs["stdout"].write(payload)
            payload = b""
        stdout = payload.decode() if kwargs.get("text") else payload
        return subprocess.CompletedProcess(args, 0, stdout, "" if kwargs.get("text") else b"")

    def run_native(self, root, args, log, *, label):
        """Produce native workflow result files without installing or running Woodpecker."""
        assert root == self.checkout
        assert args[:2] == ["woodpecker-cli", "exec"]
        assert label == "woodpecker"
        self.native_calls.append(args)
        output = Path(
            next(arg.removeprefix("JOB_OUTPUT=") for arg in args if arg.startswith("JOB_OUTPUT="))
        )
        definition = Path(args[-1])
        files = sorted(definition.glob("*.yml")) if definition.is_dir() else [definition]
        markers = output / "reports/workflows"
        markers.mkdir(parents=True)
        for path in files:
            marker = f"started\nexit={self.native_exit}\n"
            if path.stem == "ci-pytest":
                report = output / "tests/result.xml"
                report.parent.mkdir()
                failed = int(self.native_exit != 0)
                case = '<failure message="simulated failure"/>' if failed else ""
                report.write_text(
                    f'<testsuite tests="1" failures="{failed}" errors="0" skipped="0">'
                    f'<testcase name="example">{case}</testcase></testsuite>'
                )
                marker = f"started\ntests/result.xml\nexit={self.native_exit}\n"
            elif path.stem == "packages":
                for group in ("ci", "library"):
                    wheel = output / "products" / group / "fixture-0.1.0-py3-none-any.whl"
                    wheel.parent.mkdir(parents=True)
                    with ZipFile(wheel, "w") as archive:
                        archive.writestr(
                            "fixture-0.1.0.dist-info/METADATA",
                            "Name: fixture\nVersion: 0.1.0\n",
                        )
                marker = f"started\nproducts\nexit={self.native_exit}\n"
            (markers / f"{path.stem}.txt").write_text(marker)
        log.write_text("Simulated native workflow output\n")
        return self.native_exit

    def expect_dispatch(self, workflow, ref, inputs):
        args = ["workflow", "run", workflow, "--repo", self.repository, "--ref", ref]
        for name, value in inputs.items():
            args.extend(("-f", f"{name}={value}"))
        self.expect_gh(*args)
        return tuple(args)

    def origin(self, command, *, reason=None, application=None):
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
        """Partition retained output, register ZIP downloads and return group-to-ID mapping."""
        destination = self.root / f"artifacts-{run}"
        assert main(["partition", "--source", str(output), "--output", str(destination)]) == 0
        identities = {}
        for folder in sorted(destination.iterdir()):
            identity = self.next_artifact
            self.next_artifact += 1
            identities[folder.name] = identity
            archive = self.root / f"artifact-{run}-{identity}.zip"
            with ZipFile(archive, "w") as stream:
                for file in sorted(folder.rglob("*")):
                    if file.is_file():
                        stream.write(file, file.relative_to(folder).as_posix())
            name = f"build-{folder.name}-{run}-1"
            self.expect_gh(
                "api",
                f"repos/{self.repository}/actions/runs/{run}/artifacts?name={name}&per_page=100",
                response={
                    "total_count": 1,
                    "artifacts": [{"id": identity, "name": name, "expired": False}],
                },
            )
            self.expect_gh(
                "api",
                f"repos/{self.repository}/actions/artifacts/{identity}/zip",
                response=archive.read_bytes(),
            )
        return identities


@contextmanager
def mock_ci_environment(root, *, pr_workflow="ci-pytest"):
    """Provide a local CI environment and restore processes, cwd and environment on exit.

    Pytest and Behave use the same setup and external command simulation.
    """
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ))
        yield MockCI(root, stack, pr_workflow)
