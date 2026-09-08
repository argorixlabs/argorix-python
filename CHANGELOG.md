# Changelog

## 0.4.0 - 2026-09-08

### Contrato de decision de Classic Guardrails

Aditivo: nada de lo que ya funcionaba cambia de forma. `GuardrailsDecision` expone
ahora la decision completa en lugar de solo `allowed`:

- `decision` (`allow` / `transform` / `deny`), con las propiedades `transformed` y
  `policy_applied` para los dos casos que `allowed` no distingue: un texto que paso
  *modificado*, y una politica que nunca llego a correr.
- `outcome`, `reason_code` y `reason`: por que se llego a esa decision. La ausencia de
  politica aplicable es `policy_not_applicable` y siempre permite; un evaluador caido es
  `evaluator_error` y solo deniega si la aplicacion esta configurada fail-closed.
- `event_id`, `request_id`, `fail_closed`, `degraded`, `errors` y `runtime_evidence`
  (el registro firmado de la decision, cuando el servidor lo adjunta).

`evaluate()` y `evaluate_stream()` aceptan descriptores opcionales que viajan a la
evidencia y no cambian el veredicto: `request_id`, `agent_id`, `endpoint`, `step`,
`actor`, `model`, mas `include_evidence` para pedir el recibo tambien en un `allow`.
Se omiten del cuerpo cuando no se pasan, asi que un servidor anterior a este contrato
sigue aceptando el request.


## 0.3.0 - 2026-08-02

- Rebase sobre el árbol de producción. La 0.2.0 se armó desde un respaldo del repo con
  cuatro meses de atraso; su código funcionaba contra la API actual, pero no era el
  fuente operativo. Esta versión parte del fuente real.
- Sin cambios de API respecto de 0.2.0 para este paquete: la única diferencia entre el
  respaldo y producción era el prefijo `/v1`, que la 0.2.0 ya emitía.
- Si vienes de 0.2.0 no hay nada que migrar. Se publica 0.3.0 para que la versión en
  PyPI corresponda a un commit del repo operativo, y para quedar alineada con
  `argorix-guardrails-agent` 0.3.0, que sí trae cambios de fondo.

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
