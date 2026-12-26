---
kind: change_request
component: hosted-storage
purpose: Separate normal build storage and recovery from explicit website publication.
id: CR-083
title: Hosted storage and publication boundary
status: in-progress
requirements: [hosted-publication-01, hosted-publication-02, hosted-publication-03, hosted-publication-04, hosted-publication-05, hosted-publication-06]
---

# CR 083 — Hosted storage and publication boundary

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q04. The hosted publication module coordinates both build/context storage and website publication in one function. Move storage orchestration and exact recovery to storage/hosted.py; keep explicit Pages orchestration in publication. Share preparation of a single verified attempt, snapshot evidence and the existing operation report lifecycle without introducing a scheduler or service framework.
- Preserve the existing hosted CLI, Python routing entry point, report fields and filename, external artifact downloads and validation order. Retain native failure evidence before refusing invalid output; exact recovery must not update context or Pages. Recheck source identity and use the same Git leases. No new behavior or removal of legacy formats.
- Review hosted publication/storage tests with local bare Git remotes, remote recovery and release callers, context storage, native attempt verification and workflow configuration. May change mocks for relocated ownership; exercise store_run directly and retain the independent Pages test. No real Pages publication or MAIN promotion.
- Execute full source verification including Ruff, pytest, Behave and context. Record final candidate evidence in the PR and subsequent planned report.

## Report

- Verification pending.
