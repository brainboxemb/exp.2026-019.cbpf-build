---
kind: architecture
component: execution
purpose: "Execute requested jobs and retain their results."
---

# Execution

## Purpose

Run only the work requested by the user. Use the same build definitions locally and in GitHub Actions.

## Rules

### Local development

Run Python source directly from the checkout. `cli.py` defines one argparse subparser tree for all local commands. Each handler calls a named method on CIApplication and displays its result. The application creates local run directories, saves cleanup and merge evidence, stores timing, and chooses default output paths. The reporting package writes hosted publication outputs and summaries. The functional packages do not parse arguments. YAML-dependent job and context modules load only when needed. Command help describes the application operation and its arguments. It does not import implementation modules or read documentation headers. `remote` and `check-route` read environment data and accept no positional arguments. Their help must not execute an operation. Select individual tests with pytest or Behave. Unit tests in `ci/tests/unit/` are grouped by the package under test. Integration tests in `ci/tests/integration/commands/` exercise public commands, one file per command or related use case. Other integration directories exercise interacting components. Tests that replace application operations belong under `unit/`. The shared `ci/tests/support/mock_ci.py` environment supplies temporary Git repositories, registered GitHub CLI responses and simulated native workflow output for pytest and Behave; the application and CLI remain real. The environment composes the GitHub CLI simulator in `mock_github.py` and the native runner simulator in `mock_woodpecker.py`; hosted run records and controller request fixtures are in `hosted_runs.py`. The separate Behave suite in `ci/features/` checks direct job execution and refused PR requests; successful owner job dispatch and merge scenarios use the pytest command suite. No package build is needed for source tests. See [Operations](../operations.md#test-a-change).

### Job execution

| File | Responsibility |
| --- | --- |
| .ci/{pr,dev,main}.yml | Standard job requests. |
| job.pr.yml, job.dev.yml | Optional explicit custom requests for PR and DEV. |
| .woodpecker/*.yml | Define commands, dependencies and tool installation. |
| .github/workflows/ci.yml | Trusted CI controller: validate source identity, run the job and store local output. |
| .github/workflows/publication.yml | Explicit Pages preparation and deployment. |
| .github/actions/setup-woodpecker/action.yml | Install the pinned, checksum-verified CLI on the Linux x64 runner. |
| .github/actions/retain-results/action.yml | Retain actual job output as independent native artifacts. |

- A PR job or DEV job starts only on an explicit request. Dispatch the reviewed commands workflow; its build job checks out the selected source SHA, not the controller SHA. Workflow run titles implement sys05-09 through sys05-13 and are presentation only.
- Check out the exact requested revision once, at depth one.
- Use the Woodpecker local backend without cloning again.
- Workflows define the commands, dependencies and product-specific output checks. Python does not select extra work. The GitHub CI workflow does not inspect product formats or stage release output.
- A DEV merge does not start a job.
- MAIN promotion and integrated MAIN checks execute the fixed `.ci/main.yml` request. It defines the full verification and package outputs required for publication and release. Ordinary PR and DEV jobs use their own standard requests. Custom files require the explicit custom mode. Alternatively select workflows and test selectors directly for PR or DEV; merges never select custom work.

See [Explicit jobs](job.md) for request validation and parameters.

## How modules work together

```mermaid
flowchart TD
    A[Selected job file] --> B[execution.job]
    C[.woodpecker workflows] --> B
    B --> D[Woodpecker CLI]
    D --> E[Native tools]
    E --> F[Results and logs]
    B --> G[job.json]
    F --> H[Artifact retention]
    G --> H
```

## Reporting

- The trusted controller prepares a small build-trigger JSON object and Markdown header before source validation. Fetch only the standalone reporting helper at the controller SHA (not a second checkout). The source job reads that data from the runner temporary directory and retains it in job.json and the report before writing the manifest. Direct manual requests and automatic events use native event metadata. The run actor and retry initiator are separate from the original requester. Missing fields are explicit; never infer a human from the bot actor.
- The trigger header shows the PR number or DEV/MAIN, event type, original requester, application, original command, optional reason, source link, workflow actor and run/attempt. A direct manual workflow request may supply the separate reason input. A MAIN promotion candidate is a PR check of the standard MAIN job.
- The controller displays the prepared trigger header even when source validation or execution prevents a report. An older source report may lack the header: display it separately in the Actions Summary without rewriting the retained manifest-covered report.
- Retain the requested workflows, parameters, actual revision, exit code and elapsed time in job.json.
- Keep native logs and JUnit reports in the per-run output directory. In logs/events.jsonl the recorder owns event and time. The job_finished event retains the native GitHub event separately as source_event; job.json keeps its original event field.
- The source job writes its Markdown report to reports/summary.md. The CI controller (`.github/workflows/ci.yml`, Publish build summary step) publishes that exact file, including after a failed job. This is the workflow-side implementation of summary-03; inspect the workflow rather than inferring it from a Python report renderer. If no report exists, the step displays its unavailability and the observed execution status. Artifact retention and storage remain independent.
- Count tests from native reports. The aggregate remains in test_counts; test_suites records counts by CI unit, CI integration, CI Behave, library pytest and unclassified/other reports when present. CI pytest layer identity comes from the native JUnit file attribute. Old or incomplete case lists remain unclassified; an invalid report is unavailable. The same validated counts appear in the retained record and Markdown report. Missing or invalid counts are unavailable, not zero tests. Rendering and retained-record validation use the same test count fields and nonnegative integer check. A missing or contradictory success status is unavailable; an explicitly failed job retains its failure even when its native exit code is zero.
- Do not infer individual step results from an aggregate exit code.
- Record failed runs as well as successful runs.
- A dispatch request is not a passed job.
- The same CI job stores local output after execution (also on failure when the checkout is available). It writes the matching build ref and independently updates verified context. Native artifacts remain available for recovery. Pages requires a separate request.

### Report classes

```mermaid
classDiagram
    class RunReport {
        output
        kind
        job_status
        render() str
        write() str
    }
    class JobReport {
        evidence
        render()
    }
    class CommandReport {
        evidence
        command_text
        render()
    }
    RunReport ..> JobReport : renders saved job
    RunReport ..> CommandReport : renders saved command
    JobExecution ..> JobReport : writes source job summary
```

- JobReport renders one job.json result. JobExecution uses the same class to write its summary as the report command uses when reading saved output.
- CommandReport reads the command text and formats the result of the requested operation. It never runs the command.
- RunReport reads one output directory, adds the native run context and writes the command summary or the requested Actions Summary. Missing or invalid data is shown as unavailable.

## Merge

Local and remote requests call `CIApplication.merge()`, which calls `MergeOperation.run()` through `merge_pr()` in `repository/merge/operation.py`. Each object has one repository, PR number and optional expected head SHA. `check()` reads the current PR, checks its route and head, and checks its required build before returning a `MergePlan`. `run()` checks again on every call and uses that plan's SHA for the GitHub merge request. A preview is not permission to merge a later head. `policy.py` selects the merge method. The remote caller separately requests integrated MAIN verification after a successful promotion; DEV remains explicit.

```mermaid
classDiagram
    class MergeOperation {
        repository
        number
        expected_head
        check() MergePlan
        run(dry_run) dict
    }
    class MergePlan {
        number
        method
        head_sha
        target
    }
    MergeOperation ..> MergePlan : checks current PR
    MergeOperation --> RunRecorder : records checked plan
```

A successful retained job identifies the work actually executed. Under the current DEV eligibility policy, a successful selected job is sufficient evidence; the check does not establish that the standard PR verification ran. Selection of sufficient verification for a particular change remains an owner decision. Do not combine independent attempts or describe a context-only result as passed software tests.

## Branch cleanup

- `CleanupOperation.run()` reads the current branches on every call, then previews or applies the decisions. The local CLI and remote command use the same `CIApplication.cleanup()` method. Hosted apply also configures Git credentials.
- `BranchInventory` computes protected branch names, merged DEV heads and closed PR numbers once from the branch and PR lists. It returns a `BranchDecision` for each selected branch. A `SnapshotCheck` value indicates whether the caller must check generated files before deletion; the reason text is only for the report. Protected branches never need these file checks.
- Automatic cleanup deletes only exact merged DEV heads or verified closed PR/retired run snapshots. An explicit targeted request may discard an unmerged topic at its reviewed SHA. Permanent, protected and open-PR branches are always kept. Current generated storage is not a targeted cleanup candidate; only explicitly named retired refs are exempt.
- Apply checks the inspected SHA with a Git lease. Preview never deletes. The report keeps the same fields and records the result of each actual deletion.

```mermaid
classDiagram
    class CleanupOperation {
        repository
        target
        run(apply) dict
    }
    class BranchInventory {
        protected
        merged
        closed
        plan()
    }
    class BranchDecision {
        name
        sha
        eligible
        reason
        snapshot_check
        to_report()
    }
    class SnapshotCheck {
        <<enumeration>>
        RUN
        BUILD
        DOC
    }
    CleanupOperation ..> BranchInventory : reads via inspect
    BranchInventory ..> BranchDecision : decides
    BranchDecision --> SnapshotCheck : optional check
    CleanupOperation --> RunRecorder : records results
```

## Performance measurement

`RunTiming` in `reporting/hosted.py` reads one completed run and attempt, fetches every job page, and calculates intervals from the returned timestamps. An omitted attempt is resolved on each read. Missing times stay unavailable. Do not add overlapping job durations to obtain wall-clock time.

## Decisions

- Woodpecker executes build steps; Python handles requests and evidence.
- Keep source tests, packaging and documentation independent.
- Define command help in argparse, not in the implementation modules' YAML headers. This keeps local help independent of the internal package layout and the YAML reader.
