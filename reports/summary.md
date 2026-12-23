# CI run report

| Context | Value |
| --- | --- |
| Event | push |
| Ref | refs/heads/main |
| Run / attempt | 51290593492 / 1 |
| Job status before reporting | success |

## ✅ Selected tasks passed

| Property | Value |
| --- | --- |
| Revision | ebf3f5de3bc07be8dfc83cb7eff268872333bbcd |
| Scope | all |
| Selection reason | full build outside DEV pull requests |
| Workers | 2 |
| Named target | main |
| Target mode | automatic |
| Software policy | full |
| Documentation policy | full |
| Publication policy | full |
| Publication state | planned only |
| Changed paths | 0 |

### Tasks

| Task | Result | Duration | Detail |
| --- | --- | --- | --- |
| ci-build | passed | 0.501 s |  |
| ci-unit | passed | 3.492 s |  |
| ci-bdd | passed | 0.211 s |  |
| library-build | passed | 0.411 s |  |
| library-test | passed | 0.173 s |  |
| docs-build | passed | 1.179 s |  |

### Timing

| Phase | Duration |
| --- | --- |
| planning | 0.013 s |
| setup | 5.721 s |
| execution | 5.760 s |
| total | 11.500 s |

Total is the Python invocation, not the complete GitHub job duration. Parallel tasks can overlap.

### Test results

| Suite | Passed | Failed | Errors | Skipped | Evidence |
| --- | --- | --- | --- | --- | --- |
| CI unit tests | 241 | 0 | 0 | 0 | passed |
| Behave scenarios | 11 | 0 | 0 | 0 | passed |
| Library tests | 6 | 0 | 0 | 0 | passed |

### Produced files

| Output | Bytes / status |
| --- | --- |
| products/ci/ci&#95;tools-0.1.0-py3-none-any.whl | 66071 |
| products/library/cbpf&#95;build&#95;demo&#95;library-0.1.0-py3-none-any.whl | 1540 |
| Documentation site | generated |
| Logs and test reports | see artifact upload step |

See the Actions artifact upload step for retention status and full evidence.
