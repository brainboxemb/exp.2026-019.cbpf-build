# Remote command interface

## Purpose

A connector-based agent can create GitHub comments but cannot run Python on a runner or call workflow_dispatch directly. The commands workflow converts an explicit owner request into a call to existing Python functions. Developers can also use Actions → CI commands → Run workflow (MAIN).

```mermaid
flowchart TD
    A[Owner comment or manual input] --> B[Trusted MAIN workflow]
    B --> C[Identity and command validation]
    C --> D[Existing Python adapter]
    D --> E[JSON evidence and result comment]
    D --> F[Read-only CI dispatch if required]
```

| Comment | Operation |
| --- | --- |
| `/ci cleanup preview` | Inspect eligible remote branches, no deletion |
| `/ci cleanup apply` | Apply existing exact-head cleanup policy |
| `/ci merge PR HEAD_SHA preview` | Check route, candidate status and exact head |
| `/ci merge PR HEAD_SHA apply` | Merge with the required method, then request full CI |
| `/ci build dev library` | Request library-only CI on current DEV |
| `/ci build main docs` | Request documentation-only CI on current MAIN |
| `/ci timing RUN ATTEMPT` | Collect completed hosted timing |
| `/ci release prepare RUN ATTEMPT MAIN_SHA v0.1.0` | Download and verify retained MAIN output |
| `/ci release draft RUN ATTEMPT MAIN_SHA v0.1.0` | Create draft for an existing verified tag, with provenance notes |

The command must be a single line. PR and run numbers are positive integers;
SHAs are full 40-character hashes. No arbitrary shell, flags, paths, branch
names, repository names or user-supplied scripts. The repository is taken
from the actual GitHub event. Draft creation does not publish or create tags.

## Authentication and execution boundary

This personal-repository experiment authorizes only the GitHub repository
owner's numeric user ID. Both the workflow condition and Python check the
native event; external comments, bot identities, edited comments and reruns
cannot execute commands. No organization-wide access or extra secret is
required. Trusted MAIN code executes with a repository-scoped token. Build
requests dispatch the normal read-only CI workflow on DEV/MAIN; they never
execute topic or DEV code in the privileged command job.

GitHub suppresses most secondary workflow triggers from GITHUB_TOKEN writes.
After a remote merge the command explicitly dispatches full CI with the
resulting commit SHA. CI checks the requested SHA before building; if the
branch moved, it fails rather than testing another revision. Release accepts
a full successful MAIN push or dispatch, and verifies the exact run evidence.
A successful dispatch only means requested, not passed. If dispatch fails
after a successful merge, the report records the merge SHA and error; request
a fresh full build, do not repeat the merge.

## Results

The run retains command.json and operation evidence for 30 days. An issue/PR
comment links to the run; it does not include arbitrary process output.
Submit commands one at a time, because GitHub concurrency may replace a
pending run. Do not rerun mutating command events; submit a new request.
The workflow must first exist on MAIN before comment triggering works.

The [proposed target and publication architecture](target-publication-design.md) specifies how explicit named-target requests will reuse the automatic CI configuration. The command grammar above is still the implemented interface.
