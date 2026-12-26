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
            -> Storage (via hosted publication coordinator) -> Git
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
- **Verified:** publication consumes verified retained evidence. The hosted publication coordinator also orchestrates normal storage and recovery; the storage package supplies shared validation and snapshot operations. Pages publication is separately requested.
- **Independent:** command activation does not require MAIN promotion. The consumer library does not import the CI tool.
- Keep policy and side effects separate within each responsibility. Reuse `repository/github.py` for GitHub communication and `storage/snapshot/` for generated ref updates.

## Further reading

- [Execution](architecture/execution.md)
- [Jobs](architecture/job.md)
- [Commands](architecture/commands.md)
- [Publication](architecture/publication.md)
- [Component requirements and design](design/)
- [System requirements](requirements/)
- [Operations](operations.md) and [API](api.yml)
