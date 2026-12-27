---
kind: architecture
component: ci
purpose: "How CI work flows through its functional packages."
---

# CI tool architecture

The repository owner requests builds, verification, merges, cleanup and
publication through GitHub. PR and DEV jobs run only on request; MAIN
promotion triggers full verification.

## How it works

```text
Owner command
  -> Stable GitHub listener -> Active commands handler
       -> Build controller -> Exact source checkout
            -> Execution -> Woodpecker -> Build evidence
            -> Reporting -> Build report
            -> Storage -> Git
       -> Repository -> Merge or cleanup
       -> Publication -> Verified retained output -> Pages or release
       -> Reporting -> Native run timing
```

MAIN promotion also runs the dedicated MAIN job. Documentation is generated
when selected as part of a job or requested directly.

## Application and interfaces

Start in [application/application.py](../ci_tools/application/application.py). CIApplication contains the operations available to both interfaces. It selects and calls the existing build, repository, storage, publication, reporting and documentation classes. A local command and an authorized remote command use the same merge and cleanup methods; the remote MAIN promotion also requests its integrated verification job.

```mermaid
flowchart TD
    Local[Local CLI: cli.py] --> App[CIApplication]
    Remote[GitHub: CommandHandler] --> App
    App --> Job[execution/]
    App --> Repo[repository/]
    App --> Store[storage/]
    App --> Pub[publication/]
    App --> Report[reporting/]
    App --> Docs[documentation/]
```

- cli.py uses standard argparse subparsers and calls the public application interface. It owns command help, terminal output and exit-code conversion. It does not reference implementation module paths, import modules for help, create run directories, save reports, select output paths or write GitHub outputs.
- `application/application.py` owns the operation sequence and local run evidence; `application/model.py` contains typed requests without parsing; `application/dispatch.py` contains JobDispatch and WorkflowDispatch. The application does not import the command parser or interface.
- commands/ owns remote argument parsing, owner authorization and command reports. CommandHandler passes the checked request to CIApplication.
- Functional packages contain Python operations, not CLI parsers or command registrations. They do not import the interfaces or the application.
- CIApplication checks the native hosted event before choosing current build storage or Pages. Normal build execution and navigation generation load their YAML-dependent modules only when needed.
- The GitHub workflow still starts the processes and retains their artifacts; it is not a Python application class.

## Application package

```text
application/
  __init__.py     Public CIApplication import
  application.py  Operation sequence and local run evidence
  model.py        Request and argument data classes
  dispatch.py     GitHub workflow requests
```

```mermaid
classDiagram
    CLI --> CIApplication
    CommandHandler --> CIApplication
    CIApplication ..> Request
    CIApplication ..> JobDispatch
    CIApplication ..> WorkflowDispatch
    CIApplication ..> RunRecorder
    CIApplication ..> PublicationReport
    JobDispatch ..> WorkflowDispatch
    CommandHandler ..> Request
```

## Main parts

Packages are relative to `ci/ci_tools/`.

| Package | Role |
| --- | --- |
| application/ | Central application, request models and workflow dispatch. |
| cli.py | Local argument parsing and result presentation. |
| commands/ | Remote argument parsing, authorization and command evidence. |
| execution/ | Runs the selected jobs through Woodpecker. |
| repository/ | Communicates with GitHub and performs merges and cleanup. |
| storage/ | Verifies and retains build output and context. |
| publication/ | Publishes Pages and prepares releases. |
| reporting/ | Records and presents results and timing. |
| documentation/ | Generates the source index and traceability. |

## Boundaries

- **Explicit:** Woodpecker owns workflow execution and dependencies; the CI tool selects the work.
- **Exact:** bind execution, results and merges to the requested source revision.
- **Trusted:** the stable MAIN listener uses the reviewed commands ref. Owner-authorized same-repository build and storage share one runner with repository write access. Fork PRs are not executed.
- **Verified:** storage owns normal storage and exact recovery. Publication uses shared attempt validation from storage, but storage does not call publication. Pages publication is separately requested.
- **Independent:** command activation does not require MAIN promotion. The consumer library does not import the CI tool.
- Keep policy and side effects separate within each responsibility. Reuse `repository/github.py` for GitHub communication and `storage/snapshot/` for generated ref updates.

## Python object structure

Each build runs through a `JobExecution` instance. It stores the request and result and uses a separate `RunRecorder` to write the log. See [Jobs](architecture/job.md) for the class diagram. The other operation classes are reached through CIApplication; see the package-specific diagrams below.

## Further reading

- [Execution](architecture/execution.md)
- [Jobs](architecture/job.md)
- [Commands](architecture/commands.md)
- [Publication](architecture/publication.md)
- [Component requirements and design](design/)
- [System requirements](requirements/)
- [Operations](operations.md) and [API](api.yml)
