# Orinoco Procura MCP

Servidor **MCP (Model Context Protocol)** liviano y determinista para evaluación de cotizaciones de procura con trazabilidad completa en SQLite, exportación a Excel (`.xlsx`) y generación de borradores de consulta sin envío automático.

## Características principales

- **Ingesta previa a la validación:** Toda cotización entrante se registra en estado `INGESTED` con texto crudo, hash de contenido y referencia exacta a la fuente (`source_file`, `source_excerpt`), esté bien o mal formada.
- **Cero eliminaciones:** Las cotizaciones descartadas o duplicadas nunca se eliminan; permanecen en estado `DISCARDED` o `DUPLICATE` con su motivo explícito.
- **Reglas deterministas + extensibilidad humana:** Reglas base incorporadas y soporte para agregar reglas personalizadas vía `add_rule` sin modificar código.
- **No-equivalencia estricta de potencia:** `kVA PRP` no se asume equivalente a `kW COP`; dispara `NEEDS_CLARIFICATION`.
- **Log de auditoría inmutable:** Triggers en SQLite impiden `DELETE` en `quotes` y `UPDATE`/`DELETE` en `audit_log`.
- **Cero dependencias externas pesadas:** Python 3.11+, `uv`, SQLite integrado, `mcp` (FastMCP `stdio`) y `openpyxl`.

## Inicio rápido (1 comando)

### Ejecutar demo completa
```bash
cd /home/leonardo/orinoco-procura-mcp
uv run python scripts/run_demo.py
```

Esto genera en `output/`:
- `procura.db` — Base de datos SQLite con las 4 tablas (`rfqs`, `quotes`, `rules`, `audit_log`).
- `comparativo_procura.xlsx` — Libro Excel con 4 pestañas (`Comparativo`, `Descartadas`, `Reglas`, `Auditoria`).
- `reporte_comparativo.md` — Reporte resumen en Markdown con sección separada para descartadas/duplicadas.
- `borrador_proveedor.md` — Borrador de consulta a proveedores en estado `DRAFT` (sin envío).

### Ejecutar tests automatizados
```bash
cd /home/leonardo/orinoco-procura-mcp
uv run pytest
```

### Ejecutar el servidor MCP (`stdio`)
```bash
cd /home/leonardo/orinoco-procura-mcp
uv run orinoco-procura-mcp
```

Opcionalmente define `PROCURA_DB_PATH=/ruta/a/procura.db` para apuntar a una base de datos específica.

## Herramientas, Recursos y Prompts MCP

- **Resource:** `procura://guide`
- **Prompt:** `evaluar_cotizaciones_md`
- **Tools:**
  - `get_workflow_guide(rfq_id?)`
  - `create_rfq(title, min_power_kw_cop=1200.0, eur_to_usd_rate=1.10)`
  - `ingest_quote(...)`
  - `add_rule(rfq_id, name, field, operator, value, outcome, reason)`
  - `list_rules(rfq_id)`
  - `get_audit_trail(rfq_id)`
  - `evaluate_rfq(rfq_id)`
  - `export_comparison_sheet(rfq_id, output_path)`
  - `generate_supplier_draft(rfq_id)`
