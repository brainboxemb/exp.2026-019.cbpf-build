---
kind: architecture
component: commands
purpose: "Stable remote command listener, independently activated implementation and trust boundary."
---

# Commands

## Responsibilities

| Location | Responsibility |
| --- | --- |
| `.github/workflows/commands.yml` on MAIN | Receive owner comments/manual requests, enforce authorization, check out the active command implementation and retain evidence. |
| `commands` branch | Active reviewed Python repository operations and publication implementation. |
| `ci/ci_tools/commands/` | Parse and authorize remote requests and record their results. |
| `ci/ci_tools/application/application.py` | Select and execute the checked operation. |
| `.github/workflows/ci.yml` | Trusted controller for execution and local output storage on one runner. |
| `.github/workflows/publication.yml` on MAIN | Explicit Pages publication of retained evidence using the fixed commands ref. |

GitHub requires the issue_comment listener on its default branch. It does not require the implementation to live there. The listener always checks out refs/heads/commands, once, at depth one, without persisted Git credentials. The resulting immutable SHA identifies the implementation used by that invocation. Do not select the handler branch from a comment, PR or user-supplied path. The stable listener executes the handler and command report with Python alone. Load the YAML documentation parser only when parsing headers or rendering CLI help; ordinary command execution and reporting do not require it.

The workflow definitions generate the user-facing titles specified by sys05-09 through sys05-13. The stable MAIN listener displays the owner command directly, without interpreting it for presentation. The build controller displays the target and selected mode; source identity is separate (see [Publication](publication.md#execution)).

## Build trigger

The authorized native event is the source of the original requester, application, command and link. A job command may end with `--reason "text"`; the existing job-selection arguments are parsed independently. The entire command remains limited to 512 characters and one line. The reason is one nonempty quoted or unquoted argument, never shell code or a selector.

The dispatcher sends the origin as one JSON workflow input, `build_origin`, alongside the existing source and selection inputs. A verification dispatched after a MAIN merge records the promotion as the trigger while retaining the original merge request. The controller accepts forwarded origin only for the bot dispatch path, not for direct owner workflow dispatch. The origin does not authorize or select any work.

MAIN verification still dispatches the workflow on MAIN. Before that workflow supports `build_origin`, the dispatcher records that forwarding is unavailable and continues using its original inputs. The command evidence still retains the original origin. Full MAIN reporting requires the new controller on MAIN.

## Development and activation

The owner (or an authorized agent) reviews the verification and performs the guarded ref update. Activation is an explicit repository operation, not a CI command or an automatically enforced test gate. `commands-01` is implemented by the stable `.github/workflows/commands.yml` listener and its fixed-ref checkout, not by the Python parser. The navigation index currently indexes Python source and authored documents, not hidden workflow YAML; inspect the named workflow for this contract.

Develop command changes on a topic branch, run the relevant source tests and an explicit job. Activate a reviewed, tested commit on commands separately by a fast-forward with an expected-head guard. MAIN product promotion is not required. Do not automatically advance commands after a DEV merge. Record the active handler SHA; retain commands during branch cleanup. The same activated revision supplies trusted publication and exact build-output recovery. Branch write access to commands is trusted privileged code access. Restrict changes to reviewed owner operations.

## Python command objects

```mermaid
classDiagram
    class Request {
        action
        args
        reason
        arguments
        to_report()
    }
    class JobArguments {
        target
        pr
        expected_revision
        mode
        selection
    }
    class MergeArguments {
        number
        expected_head
        dry_run
    }
    class CleanupArguments {
        apply
        target
    }
    class AttemptArguments {
        run
        attempt
    }
    class ReleaseArguments {
        revision
        tag
        draft
    }
    Request ..> JobArguments
    Request ..> MergeArguments
    Request ..> CleanupArguments
    Request ..> AttemptArguments
    Request ..> ReleaseArguments
    ReleaseArguments --> AttemptArguments
```

- `request.py` checks the command line and keeps its original tokens and reason in the Request from `application/model.py`.
- `arguments.py` defines the remote command grammar once with Python's standard `argparse` subparsers, positional arguments, types and choices. It returns the existing typed argument objects. The argument classes only hold values; they do not parse token positions.
- The parser raises ValueError instead of printing help or exiting. The job parser declares `--reason` as an argparse option. It consumes the final argument as literal text, including text beginning with a hyphen. `request.py` uses standard `shlex` tokenization for the quoted reason and retains the original positional tokens for the report. Other option markers are rejected. Only CI-specific rules such as the optional SHA before workflow names and the two merge forms require additional checks.
- `Request.to_report()` keeps the original action, args and reason fields in command.json. The argument objects are not serialized into the report.
- Authorization and checks against current GitHub data are still required before executing a command.

## Command execution

```mermaid
classDiagram
    class CommandHandler {
        event
        event_name
        attempt
        run() dict
    }
    class CIApplication {
        environment
        execute_remote(repository, recorder, request) dict
        merge()
        cleanup()
        recover_build()
    }
    class JobDispatch {
        branch
        revision
        mode
        run() dict
    }
    class WorkflowDispatch {
        workflow
        ref
        inputs
        run()
    }
    CommandHandler --> RunRecorder
    CommandHandler --> CIApplication : shared application instance
    CommandHandler ..> Request : authorizes and parses
    CommandHandler ..> CIApplication : executes
    CIApplication ..> JobDispatch : resolves source
    CIApplication ..> WorkflowDispatch : requests Pages
    JobDispatch ..> WorkflowDispatch : requests CI
```

- `CommandHandler` handles one event. It checks the sender and attempt before creating the request, then writes command.json even if execution fails.
- `CIApplication` selects the operation using the parsed arguments. It checks the current PR or branch before starting a job. Merge, cleanup and release checks stay in their own packages.
- `JobDispatch` in `application/dispatch.py` builds the inputs for ci.yml. `WorkflowDispatch` passes named inputs to gh without using a shell. Pages uses the same workflow request class.
- `main()` creates a CommandHandler. After authorization, the handler calls CIApplication.execute_remote() directly. The application passes the existing JobMode and selection to JobDispatch rather than rebuilding a dictionary of optional arguments. The command line and report formats stay unchanged.

## Execution

```mermaid
flowchart TD
    A[Owner comment or manual request] --> B[Stable MAIN listener]
    B --> C[Checkout fixed commands ref]
    C --> D[Authorize and dispatch]
    D --> E[Combined CI job at requested SHA]
    D --> F[Separate explicit merge or maintenance operation]
    D --> G[Command evidence with handler revision]
```

The write token is scoped to the command execution step. Explicit PR and DEV dispatches use the fixed commands ref as the controller and check out only the requested same-repository source. The owner authorizes that code to run with the combined job's contents write permission. Fork PRs are not executed. Storage uses the existing checkout and local output. Its native workflow_dispatch event may be attributed to the GitHub Actions bot; that event is not a new privileged command. The original owner request is checked by the listener and Python. Job commands resolve the current source SHA unless one is supplied explicitly. Merge commands delegate eligibility and mutation to the merge component. Local and remote requests use the same current-head, route and retained DEV evidence checks, followed by GitHub's exact SHA guard. The optional merge check verifies eligibility without applying the merge. No arbitrary shell evaluation or rerun of an old write request. Targeted cleanup accepts a validated branch name, exact SHA and preview/apply mode; repository/cleanup/policy.py decides eligibility and operation.py performs the guarded deletion.

## Decisions

- Use Python's standard `argparse` for the remote command grammar instead of maintaining custom syntax parsers. Keep the existing command spelling and Python-only listener; do not add a CLI dependency.

- Use a fixed commands branch to activate reviewed handlers without promoting MAIN.
- Keep command authorization and Pages publication separate; combine build and storage on one runner.
