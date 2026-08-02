# Changelog

## 0.2.0 - 2026-08-01

### Rebranding

- Renombrado de `governanceai` a `argorix`. El paquete `governanceai` queda publicado
  como shim de compatibilidad que depende de `argorix` y lo reexporta.
- `GovernanceAIClient` → `ArgorixClient`, `GovernanceAIError` → `ArgorixError`. Los
  nombres anteriores siguen exportados como alias.
- CLI `governanceai-bom` → `argorix-bom`.
- Variables de entorno `ARGORIX_API_URL`, `ARGORIX_APP_NUMBER`, `ARGORIX_APP_API_KEY`,
  `ARGORIX_POLICY_ID`, `ARGORIX_SESSION_COOKIE`, con fallback a los nombres legados.

### Nuevo

- `evaluate_stream()` y `evaluate_streamed_decision()` sobre
  `POST /v1/guardrails/evaluate/stream` (SSE con eventos `start`, `result`, `end`, `error`).
- `ArgorixClient.from_env()` para construir el cliente desde el entorno.
- Respuestas tipadas: `GuardrailsDecision`, `GuardrailsState`, `GuardrailsFinding`,
  `GuardrailsEvaluation`, con `raw` y acceso tipo diccionario para campos nuevos.
- `decision.blocked` y `decision.highest_severity`.
- `client.telemetry` y `client.reset_telemetry()`.
- Header `User-Agent: argorix-python/<versión>` en todas las requests.
- `base_url` normaliza un sufijo `/v1` para no duplicar el prefijo.
- Marcador `py.typed`: el paquete distribuye sus tipos.

### Cambios de comportamiento

- `install()` y `heartbeat()` devuelven `GuardrailsState` en vez de `dict`; el acceso por
  clave se mantiene.
- `decision.findings` pasa de `list[dict]` a `list[GuardrailsFinding]`; el acceso por
  clave se mantiene.
- `apply()` se conserva como alias de `evaluate()`.

## 0.1.0 - 2026-03-22

- Published the canonical Python package name `governanceai`.
- Preserved backward-compatible imports for `governance_guardrails_sdk`.
- Added configurable timeout and retry controls to the runtime client.
- Added structured `GovernanceAIError` with HTTP status and response body details.
- Expanded release documentation, examples, tests, and packaging metadata.
