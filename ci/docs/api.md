---
kind: api
component: ci
purpose: "Command and Python interfaces of the CI tool."
---

# CI tool API

The installed package is `ci_tools`. From a source checkout, use `ci.ci_tools` instead. The package does not re-export functions at its root.

## Command API

| Entry point | Purpose |
| --- | --- |
| `python -m ci` / `ci-tools` | Run the same command dispatcher |
| `build TARGET` | Select and execute a named target from root `build.yml` |
| `context` | Generate the source navigation index |
| `report`, `timing`, `benchmark` | Read or measure build results |
| `stage`, `release` | Reuse verified output |
| `merge`, `cleanup` | Repository maintenance |
| `/ci ...` | Owner-authorized GitHub commands |

Use [Operations](operations.md) for arguments, examples and permissions. Workflow-only commands are not consumer interfaces.

## Python API

These are the existing Python interfaces for planning and executing builds. The project does not yet declare a versioned, stable Python API for third-party consumers. The source defines the signatures and behavior.

| Module in `ci_tools` | Function or class | Input and result |
| --- | --- | --- |
| `model` | `BuildRequest(scope, changed_paths=())` | Requested scope and paths |
| `model` | `BuildPlan(tasks)` | Ordered selected tasks |
| `planning.planner` | `plan(request) -> BuildPlan` | Select tasks without running them |
| `planning.targets` | `load(text) -> Configuration` | Validate build.yml text |
| `planning.targets` | `select(target, comparison) -> BuildPlan` | Select tasks for a named target |
| `execution.ports` | `TaskRunner.run(task, log) -> int` | Execute one task and return its exit code |
| `execution.executor` | `execute(plan, runner, recorder, *, workers=1) -> BuildResult` | Run selected tasks |
| `adapters.process` | `SubprocessRunner(root, commands)` | Run native argument vectors in a checkout |
| `reporting.recorder` | `RunRecorder(output)` | Create a fresh run directory and record events |
| `reporting.context` | `generate(root) -> dict` | Generate the navigation index |

### Plan a build

```python
from ci_tools.model import BuildRequest, Scope
from ci_tools.planning.planner import plan

selected = plan(BuildRequest(Scope.CI))
print(selected.tasks)
```

- Planning has no external side effects.
- A plan contains task identities, not shell commands.
- Invalid named-target configuration raises `ValueError`.

### Execute a plan

```python
from pathlib import Path
from ci_tools.adapters.process import SubprocessRunner
from ci_tools.adapters.project import commands
from ci_tools.execution.executor import execute
from ci_tools.model import BuildRequest, Scope
from ci_tools.planning.planner import plan
from ci_tools.reporting.recorder import RunRecorder

root = Path.cwd()
output = root / "build" / "api-example"
selected = plan(BuildRequest(Scope.CI))
recorder = RunRecorder(output)
runner = SubprocessRunner(root, commands(output))
result = execute(selected, runner, recorder, workers=2)
print(result.passed)
```

- Run from the consuming checkout with build tools already installed.
- The output directory must not exist.
- `BuildResult.tasks` contains `TaskResult` records with status, duration, exit code and reason.
- `BuildResult.passed` is true if all selected tasks passed, including an empty plan.
- Direct execution does not perform the CLI's full setup, final report, artifact upload or publication.

## Boundaries

- Build selection and execution are separate from GitHub publication.
- GitHub and filesystem adapters are implementation modules, not a separate remote service API.
- Requirements define required behavior. See [architecture](architecture.md) for module ownership and dependencies.
- For individual functions and methods, read their source docstrings or the generated context index. Do not duplicate every signature here.
