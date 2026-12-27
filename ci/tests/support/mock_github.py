"""
---
kind: test_support
component: mock-github
purpose: Simulate GitHub CLI requests and retained artifact downloads.
subject: ci/tests
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import json
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

from ci.ci_tools.cli import main


class MockGitHub:
    """Register external GitHub responses and retain the requests made by the application.

    Unregistered commands fail instead of reaching GitHub. Legacy downloads copy
    retained files; split artifacts use actual ZIP archives and the production downloader.
    """

    def __init__(self, root, repository, local_run):
        self.root = root
        self.repository = repository
        self._run = local_run
        self.responses = {}
        self.legacy_downloads = {}
        self.next_artifact = 1
        self.gh_calls = []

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
        prefix = ("run", "download", str(run), "--repo", self.repository, "--name", name, "--dir")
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

    def expect_dispatch(self, workflow, ref, inputs):
        args = ["workflow", "run", workflow, "--repo", self.repository, "--ref", ref]
        for name, value in inputs.items():
            args.extend(("-f", f"{name}={value}"))
        self.expect_gh(*args)
        return tuple(args)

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
