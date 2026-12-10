# Instrucciones de Uso y Evaluación — Orinoco Procura MCP

## 1. Propósito de la herramienta
**Orinoco Procura MCP** es un servidor **Model Context Protocol (MCP)** liviano y determinista para la evaluación auditable de cotizaciones de procura.

Su objetivo es garantizar que ninguna cotización recibida se pierda ni se modifique silenciosamente, y que toda regla de negocio (conversión de moneda, unidades técnicas incompatibles, faltantes, duplicados y criterios personalizados) se ejecute de forma reproducible sobre **SQLite** sin depender de servicios externos, Docker ni API keys.

---

## 2. Qué hace el sistema (Funcionalidad)

1. **Ingesta previa a la validación (`INGESTED`)**
   - Toda cotización se guarda en base de datos **antes** de validarse, incluso si está incompleta o mal formada (`parsed_ok=False`).
   - Se conserva el texto crudo (`raw_text`), un hash SHA-256 (`content_hash`) y la referencia exacta a la fuente (`source_file`, `source_excerpt`).

2. **Trazabilidad sin eliminaciones**
   - Ninguna cotización se borra jamás. La tabla `quotes` y la tabla `audit_log` están protegidas por *triggers* en SQLite que impiden `DELETE` (y `UPDATE` en `audit_log`).
   - Las cotizaciones rechazadas o repetidas permanecen explícitamente en estado `DISCARDED` o `DUPLICATE` con su motivo detallado.

3. **Evaluación determinista (`evaluate_rfq`)**
   - **Mal formadas:** las cotizaciones con `parsed_ok=False` pasan a `DISCARDED` conservando su registro original.
   - **Duplicados exactos:** detecta ofertas idénticas mediante `content_hash` (por ejemplo, `A2` respecto a `A`) y las marca como `DUPLICATE` enlazando `duplicate_of_quote_id`.
   - **Conversión de moneda:** convierte `EUR` a `USD` usando la tasa configurada en la solicitud (por defecto `1.10`).
   - **No-equivalencia técnica estricta:** unidades como `kVA PRP` no se asumen equivalentes a `kW COP`; disparan `NEEDS_CLARIFICATION`.
   - **Reglas base incluidas:**
     - `missing_power` → `DISCARDED`
     - `missing_price` → `DISCARDED`
     - `missing_warranty` → `NEEDS_CLARIFICATION`
     - `incompatible_power_unit` (`!= kW COP`) → `NEEDS_CLARIFICATION`
     - `below_min_power` (`< 1200 kW COP`) → `DISCARDED`
   - **Reglas personalizadas (`add_rule`):** permite agregar reglas adicionales desde fuera del código sobre los campos de la cotización usando operadores `lt`, `lte`, `gt`, `gte`, `eq`, `neq`, `missing`, `in`, `not_in` y resultados `DISCARDED`, `NEEDS_CLARIFICATION` o `FLAG`.

4. **Salidas generadas**
   - **Base de datos SQLite (`procura.db`):** tablas `rfqs`, `quotes`, `rules` y `audit_log`.
   - **Libro Excel (`comparativo_procura.xlsx`):** 4 pestañas (`Comparativo` con cotizaciones activas, `Descartadas` con `DISCARDED`/`DUPLICATE`, `Reglas` y `Auditoria`).
   - **Reporte y borrador (`reporte_comparativo.md` y `borrador_proveedor.md`):** resumen comparativo con sección separada para descartadas/duplicadas y borrador de consulta a proveedores en estado `DRAFT` (sin envío automático).
   - **Visor web autónomo (`visor_procura.html`):** archivo HTML autocontenido que se abre directamente en cualquier navegador para inspeccionar todas las tablas, reglas, auditoría y borrador sin levantar un servidor.

---

## 3. Requisitos previos
- **Python 3.11+**
- **`uv`** (gestor de paquetes y entornos Python)

No requiere Docker, bases de datos externas ni variables de entorno con API keys.

---

## 4. Instalación y verificación rápida

Desde la raíz del proyecto:

1. **Instalar dependencias en un entorno aislado:**
   ```bash
   uv sync
   ```

2. **Ejecutar las pruebas automatizadas:**
   ```bash
   uv run pytest -v
   ```
   Valida el flujo completo sobre el caso de prueba (`A`, `B`, `C`, `A2`, cotización mal formada `D`, regla personalizada sobre plazo de entrega, potencia mínima inferior, inmutabilidad en SQLite, exportación `.xlsx`, borrador `DRAFT` y visor HTML).

3. **Ejecutar la demo sobre los datos de ejemplo (`data/cotizaciones.md`):**
   ```bash
   uv run python scripts/run_demo.py
   ```
   Al finalizar, crea la carpeta `output/` con:
   - `output/procura.db`
   - `output/comparativo_procura.xlsx`
   - `output/reporte_comparativo.md`
   - `output/borrador_proveedor.md`
   - `output/visor_procura.html` (puede abrirse directamente en el navegador)

---

## 5. Uso como servidor MCP (`stdio`)

Para conectarlo a cualquier cliente compatible con MCP (Claude Desktop, Cursor, Antigravity, Windsurf, etc.):

```json
{
  "mcpServers": {
    "orinoco-procura": {
      "command": "uv",
      "args": ["--directory", "/ruta/a/orinoco-procura-mcp", "run", "orinoco-procura-mcp"],
      "env": {
        "PROCURA_DB_PATH": "/ruta/a/orinoco-procura-mcp/output/procura.db"
      }
    }
  }
}
```

### Herramientas, recursos y prompts expuestos
- **Recurso:** `procura://guide`
- **Prompt:** `evaluar_cotizaciones_md`
- **Herramientas:**
  - `get_workflow_guide`
  - `create_rfq`
  - `ingest_quote`
  - `add_rule`
  - `list_rules`
  - `get_audit_trail`
  - `evaluate_rfq`
  - `export_comparison_sheet`
  - `generate_supplier_draft`
  - `export_html_viewer`
