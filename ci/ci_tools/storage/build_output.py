"""
---
kind: implementation
component: build-output
purpose: >-
  Find the build/* branch for the run and check the saved files against manifest.json.
  Read local files or download the matching GitHub Actions artifacts.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import subprocess
from pathlib import Path
from zipfile import BadZipFile

from ..repository.github import gh_json
from .artifact_download import download_group
from .artifacts import fingerprint
from .evidence import read_json, safe_file


def target_branch(repository: str, producer: dict, record: dict) -> str:
    """Find the build branch for the current source commit or open PR.

    Implements hosted-publication-02.
    """
    branch = producer["head_branch"]
    sha = producer["head_sha"]
    base = f"repos/{repository}"
    if (
        producer["event"] != "pull_request"
        and branch in ("main", "dev")
        and not producer.get("requested_pr")
    ):
        if gh_json("api", f"{base}/git/ref/heads/{branch}")["object"]["sha"] != sha:
            raise ValueError("Integrated source changed")
        return f"build/{branch}"
    pr = producer.get("requested_pr") or (record.get("build") or {}).get("pr")
    if pr is None:
        candidates = producer.get("pull_requests") or []
        if not candidates and producer["event"] == "workflow_dispatch":
            # A failed checkout may leave no job.json. Look for an open PR with the
            # same repository and head SHA; do not guess if more than one matches.
            from urllib.parse import quote

            owner = repository.split("/")[0]
            candidates = gh_json(
                "api",
                f"{base}/pulls?state=open&head={quote(owner + ':' + branch, safe='')}&per_page=100",
            )
        if len(candidates) != 1:
            raise ValueError("Expected one native PR identity")
        pr = candidates[0]["number"]
    if type(pr) is not int or pr < 1:
        raise ValueError("Invalid PR identity")
    current = gh_json("api", f"{base}/pulls/{pr}")
    if not (
        current["number"] == pr
        and current["state"] == "open"
        and current["base"]["ref"] in ("dev", "main")
        and current["base"]["repo"]["full_name"] == repository
        and current["head"]["repo"]["full_name"] == repository
        and current["head"]["ref"] == branch
        and current["head"]["sha"] == sha
    ):
        raise ValueError("PR source changed or closed")
    return f"build/pr-{pr}"


def collect_output(
    repository: str,
    producer: dict,
    source: Path,
    record: dict,
    transfers: list[dict],
    *,
    local: bool = False,
) -> None:
    """Check output file hashes, downloading each needed artifact at most once.

    Implements hosted-publication-04.
    """
    errors = []
    inventory = {}
    if (source / "manifest.json").is_file():
        try:
            manifest = read_json(source, "manifest.json")
            inventory = {**manifest["files"], **manifest.get("context_files", {})}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
    groups = {"products", "documentation", "context"}
    expected = {name.split("/")[0] for name in inventory}
    if expected - groups - {"job.json", "run.json", "reports"}:
        expected.add("diagnostics")
    for group in () if local else ("documentation", "products", "context", "diagnostics"):
        if inventory and group not in expected:
            continue
        try:
            transfer = download_group(
                repository, producer["id"], producer["run_attempt"], group, source, required=False
            )
            if transfer is not None:
                transfers.append(transfer)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            BadZipFile,
            subprocess.CalledProcessError,
        ) as exc:
            errors.append(f"{group}: {exc}")
    missing = []
    for name, info in inventory.items():
        try:
            if fingerprint(safe_file(source, name)) != info:
                errors.append(f"Retained file checksum mismatch: {name}")
        except (OSError, ValueError):
            missing.append(name)
    if record["build_evidence"] == "invalid":
        errors.append("Invalid report evidence")
    record["missing_files"] = sorted(missing)
    record["output_errors"] = errors
    record["output_evidence"] = (
        "invalid"
        if errors
        else "partial"
        if missing
        else "verified"
        if inventory and record["build_evidence"] == "verified"
        else "unavailable"
    )
