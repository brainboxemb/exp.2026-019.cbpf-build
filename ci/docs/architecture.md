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

## Main parts

Packages are relative to `ci/ci_tools/`.

| Package | Role |
| --- | --- |
| commands/ | Accepts owner commands and dispatches operations. |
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

Each build runs through a `JobExecution` instance. It stores the request and result and uses a separate `RunRecorder` to write the log. See [Jobs](architecture/job.md) for the class diagram. Other packages keep their existing entry points.

## Further reading

- [Execution](architecture/execution.md)
- [Jobs](architecture/job.md)
- [Commands](architecture/commands.md)
- [Publication](architecture/publication.md)
- [Component requirements and design](design/)
- [System requirements](requirements/)
- [Operations](operations.md) and [API](api.yml)
