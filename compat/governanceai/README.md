# governanceai (deprecated)

Governance AI is now **Argorix**. This package has been renamed to
[`argorix-guardrails`](https://pypi.org/project/argorix-guardrails/).

`governanceai` 0.2.0 contains no implementation of its own. It depends on `argorix` and
re-exports it, so existing code keeps running while you migrate. Importing it emits a
`DeprecationWarning`.

## Migrate

```bash
pip uninstall governanceai
pip install argorix-guardrails
```

```diff
-from governanceai import GovernanceAIClient
-client = GovernanceAIClient(base_url=..., app_number=..., app_api_key=...)
-decision = client.apply("user prompt", stage="input")
+from argorix import ArgorixClient
+client = ArgorixClient(base_url=..., app_number=..., app_api_key=...)
+decision = client.evaluate("user prompt", stage="input")
```

The CLI `governanceai-bom` is now `argorix-bom`. Both are installed by their respective
packages and take the same arguments.

`GovernanceAIClient`, `GovernanceGuardrailsClient` and `GovernanceAIError` remain
available as aliases inside `argorix` itself, so an import-only change is enough to get
started; renaming the symbols can follow later.

See the [`argorix-guardrails` README](https://pypi.org/project/argorix-guardrails/) for the full API,
including the streaming evaluation endpoint added in 0.2.0.
