---
kind: requirements
component: build-selection
purpose: Specify the observable contract for named build policy.
---

# Requirements

## REQ_TARGET_CONFIGURATION

Before selecting tasks, the tool shall validate the root `build.yml`. It shall reject unknown or duplicate fields, invalid policies, undefined event defaults and publication destinations that violate the permanent verification policy. YAML must be loaded without constructing arbitrary Python objects.

## REQ_TARGET_SELECTION

A valid named target shall select only its requested software scope and documentation policy. An affected build shall select software from the changed paths. Documentation marked changed shall be selected for authored site changes or a full fallback, rather than automatically for every source change. Task identities shall be unique and returned in the existing task order.

## REQ_TARGET_RESOLUTION

For an automatic DEV pull request, use the verified base policy when the comparison is valid and the configuration is unchanged. If comparison or base configuration cannot be established, or the configuration changed, select full verification without publication. Promotion and integrated defaults shall require full verification. Explicit unknown targets shall fail; permanent publication intent shall match the integrated branch. A local build records intent but does not publish.

Design: [DES_TARGET_SELECTION](architecture.md#des_target_selection). Verification: [test specification](verification.md#test-specification). The initial scope covers named targets only; other requirements will be documented with their owning components.

## REQ_RUN_STORAGE

Each completed same-repository CI attempt shall have its own parentless generated `runs/<run-id>-<attempt>` ref containing exactly one compact record. No unrelated run ref shall be fetched or rewritten during its publication. Explicit cleanup shall retain protected, active, recent or unverified refs and delete expired verified attempt refs using an exact SHA lease.

## REQ_SOURCE_DOCUMENTATION

Original project documentation shall have one canonical source directory, root `docs/` on DEV and MAIN. Generated YAML navigation shall reference the original source revision without copying complete authored documents. HTML and navigation shall remain independently executable.
