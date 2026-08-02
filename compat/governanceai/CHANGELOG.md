# Changelog

## 0.2.0 - 2026-08-01

- Deprecated in favour of `argorix` following the Governance AI → Argorix rebrand.
- Replaced the implementation with a thin shim that depends on `argorix-guardrails>=0.2.0` and
  re-exports it, so `import governanceai` and `import governance_guardrails_sdk` keep
  working unchanged.
- Importing the package now emits a `DeprecationWarning` with migration instructions.
- `governanceai-bom` now delegates to `argorix.bom_cli`.

## 0.1.0 - 2026-03-22

- Published the canonical Python package name `governanceai`.
- Preserved backward-compatible imports for `governance_guardrails_sdk`.
- Added configurable timeout and retry controls to the runtime client.
- Added structured `GovernanceAIError` with HTTP status and response body details.
- Expanded release documentation, examples, tests, and packaging metadata.
