# Architecture implementation status

Status: not-built | partial | built | deviates. Source conformance and actual hosted verification are distinct. See [architecture](architecture.md) for design rules.

| Component or rule | Status | CR | Remark |
| --- | --- | --- | --- |
| model | built | CR-043 | Shared task and result types |
| planning | built | CR-043 | Target selection and cleanup policy; no repository I/O |
| execution | built | CR-043 | Dependency-ready tasks and TaskRunner boundary |
| adapters | built | CR-043 | Native Git, GitHub and subprocess operations |
| reporting | built | CR-043 | Run evidence, inventory, context generation |
| commands | built | CR-043 | Fixed owner-authorized grammar |
| cli | built | CR-043 | Local/hosted composition |
| Library public API | built | CR-043 | Example package, independent of tooling |
| Exact source and checksum validation | built | CR-042 | Existing publisher checks; hosted changes require promotion |
| Independent context-only request | built | CR-041 | Empty software/site plan; integrated DEV verified, independent hosted timing not established |
| Authored source docs | built | CR-042 | Root docs on DEV; MAIN promotion pending |
| Per-attempt run refs | partial | CR-042 | Implemented and tested on DEV; trusted MAIN still writes legacy run until promotion |
| Source ref protection | built | CR-042 | Generated namespace and SHA leases |
| Task and test result semantics | built | CR-043 | Selected outcomes and unavailable evidence distinct |
| Native Pages deployment | partial | CR-042 | Snapshot storage succeeded; separate Deploy Pages job failed on run 51004272193 |
| Permanent integrated build defaults | built | CR-043 | Full verification and site build; context-only explicit route separate |
| PR job.yml | not-built | | Reserved; no implementation |
| CAD task execution | not-built | | Outside current experiment |
