# CR 034 — Publish independent documentation snapshots

Continue the local context tree from PR 35. A connector-only agent reads catalog.yml and relevant records on doc/dev or doc/main without checking out source or building HTML. Source revision in manifest.yml binds every source lookup to the exact Git commit.

The context generator also copies authored Markdown to docs/<original-source-path>; each Markdown record names the copy. Keep the existing source-relative paths and relationships. Rendered HTML remains in the existing website output.

On successful integrated push or documentation-only CI, generate the same context tree and retain it as a separate build-context artifact. The existing report manifest records its hashes separately from legacy product inventory, so older MAIN publishers can still consume normal DEV build output. Trusted MAIN verifies the native run, clean exact revision, and all retained context bytes before replacing only doc/main or doc/dev, using the existing parentless leased snapshot adapter. No producer checkout or commands in the write job. A documentation-only run can publish the context without downloading wheels or HTML. Protect both generated refs from topic cleanup.

Verify actual Git snapshot replacement, old/failed source refusal, exact byte inventory, unchanged other refs, docs-only transfer and Markdown copies. After promotion to MAIN, verify the live generated refs; DEV requires a fresh eligible run with the trusted MAIN publisher. No doc/test or extra service.
