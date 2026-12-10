from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from procura_mcp.db import Database
from procura_mcp.drafter import generate_supplier_draft as generate_draft_op
from procura_mcp.exporter import export_comparison_sheet as export_sheet_op
from procura_mcp.viewer import export_html_viewer as export_html_op
from procura_mcp.rules import (
    ALLOWED_RULE_FIELDS,
    SUPPORTED_OPERATORS,
    SUPPORTED_OUTCOMES,
    add_rule as add_rule_op,
    create_rfq as create_rfq_op,
    evaluate_rfq as evaluate_rfq_op,
    ingest_quote as ingest_quote_op,
    list_rules as list_rules_op,
)

mcp = MCPServer("orinoco-procura-mcp")

WORKFLOW_GUIDE = """# Guia Operativa: Servidor MCP de Procura Verificable

## Flujo Recomendado (Paso a Paso)
1. **Crear RFQ:** Llama a `create_rfq(title, min_power_kw_cop=1200.0, eur_to_usd_rate=1.10)`.
   Esto inicializa las reglas base deterministas (`missing_power`, `missing_price`, `missing_warranty`,
   `incompatible_power_unit`, `below_min_power`).
2. **Leer archivo `.md` de cotizaciones:** El agente lee cada bloque del archivo `.md` conservando
   `source_file` y `source_excerpt` (linea o encabezado exacto).
3. **Ingestar TODAS las cotizaciones antes de validar:** Llama a `ingest_quote(...)` por cada bloque,
   incluso si esta incompleto o mal formado (`parsed_ok=False`). Ninguna cotizacion se borra jamas.
4. **Reglas personalizadas (opcional):** El verificador humano puede llamar a `add_rule(...)` para agregar
   reglas deterministas adicionales sin modificar codigo.
   - Campos permitidos: `supplier_code`, `power_value`, `power_unit`, `price_amount`, `currency`,
     `price_usd`, `delivery_days`, `warranty_months`.
   - Operadores: `lt`, `lte`, `gt`, `gte`, `eq`, `neq`, `missing`, `in`, `not_in`.
   - Resultados (`outcome`): `DISCARDED`, `NEEDS_CLARIFICATION`, `FLAG`.
5. **Evaluar RFQ:** Llama a `evaluate_rfq(rfq_id)` para detectar duplicados (`DUPLICATE`), descartar
   mal formadas (`DISCARDED`), convertir `EUR -> USD`, y ejecutar todas las reglas activas.
6. **Exportar Excel:** Llama a `export_comparison_sheet(rfq_id, output_path)` para generar el `.xlsx`
   con 4 pestanas (`Comparativo`, `Descartadas`, `Reglas`, `Auditoria`).
7. **Generar reporte y borrador:** Llama a `generate_supplier_draft(rfq_id)` para obtener el reporte
   comparativo en Markdown y el borrador de consulta al proveedor en estado `DRAFT` (sin envio).
"""


def _get_db() -> Database:
    db_path = os.environ.get("PROCURA_DB_PATH", "procura.db")
    return Database(db_path)


@mcp.resource("procura://guide")
def get_procura_guide_resource() -> str:
    return WORKFLOW_GUIDE


@mcp.tool()
def get_workflow_guide(rfq_id: int | None = None) -> dict[str, Any]:
    response: dict[str, Any] = {
        "guide": WORKFLOW_GUIDE,
        "supported_operators": sorted(SUPPORTED_OPERATORS),
        "supported_outcomes": sorted(SUPPORTED_OUTCOMES),
        "allowed_rule_fields": sorted(ALLOWED_RULE_FIELDS),
    }
    if rfq_id is not None:
        db = _get_db()
        response["active_rules"] = list_rules_op(db, rfq_id)
    return response


@mcp.prompt()
def evaluar_cotizaciones_md(file_path: str = "data/cotizaciones.md") -> str:
    return (
        f"Lee el archivo `{file_path}` con cotizaciones de procura y ejecuta el flujo verificable:\n"
        "1. Llama a `create_rfq` con los parametros tecnicos y cambiarios del proyecto.\n"
        "2. Por cada bloque de cotizacion en el `.md`, llama a `ingest_quote` ANTES de validar "
        "(si un bloque esta mal formado o ilegible, registralo con `parsed_ok=False` y `ingest_notes`).\n"
        "3. Si el usuario indico criterios adicionales, agregalos con `add_rule`.\n"
        "4. Ejecuta `evaluate_rfq` para clasificar cotizaciones, detectar duplicados y convertir monedas.\n"
        "5. Genera la hoja `.xlsx` con `export_comparison_sheet` y el borrador con `generate_supplier_draft`.\n"
        "6. Presenta los resultados separando claramente las cotizaciones activas de las descartadas/duplicadas."
    )


@mcp.tool()
def create_rfq(
    title: str,
    min_power_kw_cop: float = 1200.0,
    eur_to_usd_rate: float = 1.10,
) -> dict[str, Any]:
    db = _get_db()
    return create_rfq_op(
        db=db,
        title=title,
        min_power_kw_cop=min_power_kw_cop,
        eur_to_usd_rate=eur_to_usd_rate,
    )


@mcp.tool()
def ingest_quote(
    rfq_id: int,
    raw_text: str,
    source_file: str,
    source_excerpt: str,
    supplier_code: str | None = None,
    power_value: float | None = None,
    power_unit: str | None = None,
    price_amount: float | None = None,
    currency: str | None = None,
    delivery_days: int | None = None,
    warranty_months: int | None = None,
    parsed_ok: bool = True,
    ingest_notes: str | None = None,
) -> dict[str, Any]:
    db = _get_db()
    return ingest_quote_op(
        db=db,
        rfq_id=rfq_id,
        raw_text=raw_text,
        source_file=source_file,
        source_excerpt=source_excerpt,
        supplier_code=supplier_code,
        power_value=power_value,
        power_unit=power_unit,
        price_amount=price_amount,
        currency=currency,
        delivery_days=delivery_days,
        warranty_months=warranty_months,
        parsed_ok=parsed_ok,
        ingest_notes=ingest_notes,
    )


@mcp.tool()
def add_rule(
    rfq_id: int,
    name: str,
    field: str,
    operator: str,
    value: str,
    outcome: str,
    reason: str,
) -> dict[str, Any]:
    db = _get_db()
    return add_rule_op(
        db=db,
        rfq_id=rfq_id,
        name=name,
        field=field,
        operator=operator,
        value=value,
        outcome=outcome,
        reason=reason,
    )


@mcp.tool()
def list_rules(rfq_id: int) -> list[dict[str, Any]]:
    db = _get_db()
    return list_rules_op(db=db, rfq_id=rfq_id)


@mcp.tool()
def get_audit_trail(rfq_id: int) -> list[dict[str, Any]]:
    db = _get_db()
    db.get_rfq(rfq_id)
    return db.get_audit_trail(rfq_id)


@mcp.tool()
def evaluate_rfq(rfq_id: int) -> dict[str, Any]:
    db = _get_db()
    return evaluate_rfq_op(db=db, rfq_id=rfq_id)


@mcp.tool()
def export_comparison_sheet(rfq_id: int, output_path: str) -> dict[str, Any]:
    db = _get_db()
    return export_sheet_op(db=db, rfq_id=rfq_id, output_path=output_path)


@mcp.tool()
def generate_supplier_draft(rfq_id: int) -> dict[str, Any]:
    db = _get_db()
    return generate_draft_op(db=db, rfq_id=rfq_id)


@mcp.tool()
def export_html_viewer(rfq_id: int, output_path: str) -> dict[str, Any]:
    db = _get_db()
    return export_html_op(db=db, rfq_id=rfq_id, output_path=output_path)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
