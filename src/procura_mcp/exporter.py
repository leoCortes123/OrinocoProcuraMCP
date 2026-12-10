from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from procura_mcp.db import Database

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
DISCARDED_FILL = PatternFill(start_color="833C0C", end_color="833C0C", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
COMPLIANT_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
CLARIFICATION_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
REJECTED_ROW_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")


def _write_table(
    ws: Worksheet,
    headers: list[str],
    rows: list[list[Any]],
    header_fill: PatternFill = HEADER_FILL,
    status_col_index: int | None = None,
) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_data in rows:
        ws.append(row_data)

    for row_idx in range(2, len(rows) + 2):
        row_fill: PatternFill | None = None
        if status_col_index is not None:
            status_val = ws.cell(row=row_idx, column=status_col_index).value
            if status_val == "COMPLIANT":
                row_fill = COMPLIANT_FILL
            elif status_val == "NEEDS_CLARIFICATION":
                row_fill = CLARIFICATION_FILL
            elif status_val in {"DISCARDED", "DUPLICATE"}:
                row_fill = REJECTED_ROW_FILL

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if row_fill is not None:
                cell.fill = row_fill

    for col_idx in range(1, len(headers) + 1):
        max_len = len(headers[col_idx - 1])
        for row_idx in range(2, len(rows) + 2):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                first_line = str(val).splitlines()[0] if str(val) else ""
                max_len = max(max_len, len(first_line))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 45)

    ws.freeze_panes = "A2"


def export_comparison_sheet(
    db: Database,
    rfq_id: int,
    output_path: str | Path,
    actor: str = "system",
) -> dict[str, Any]:
    db.get_rfq(rfq_id)
    quotes = db.get_quotes(rfq_id)
    rules = db.get_rules(rfq_id, active_only=False)
    audit_events = db.get_audit_trail(rfq_id)

    active_quotes = [q for q in quotes if q["status"] in {"COMPLIANT", "NEEDS_CLARIFICATION"}]
    active_quotes.sort(key=lambda q: (q["price_usd"] is None, q["price_usd"] or 0.0, q["id"]))
    discarded_quotes = [q for q in quotes if q["status"] in {"DISCARDED", "DUPLICATE"}]

    wb = Workbook()

    ws_comp = wb.active
    if ws_comp is None:
        raise RuntimeError("Workbook has no active worksheet")
    ws_comp.title = "Comparativo"
    comp_headers = [
        "ID",
        "Proveedor",
        "Potencia",
        "Unidad",
        "Precio Original",
        "Moneda",
        "Precio USD",
        "Entrega (dias)",
        "Garantia (meses)",
        "Estado",
        "Observaciones / Faltantes",
        "Campos Faltantes",
        "Archivo Fuente",
        "Extracto Fuente",
    ]
    comp_rows = [
        [
            q["id"],
            q["supplier_code"] or "SIN_CODIGO",
            q["power_value"],
            q["power_unit"],
            q["price_amount"],
            q["currency"],
            q["price_usd"],
            q["delivery_days"],
            q["warranty_months"],
            q["status"],
            q["status_reason"],
            q["missing_fields"] or "",
            q["source_file"],
            q["source_excerpt"],
        ]
        for q in active_quotes
    ]
    _write_table(ws_comp, comp_headers, comp_rows, HEADER_FILL, status_col_index=10)

    ws_disc = wb.create_sheet(title="Descartadas")
    disc_headers = [
        "ID",
        "Proveedor",
        "Estado",
        "Duplicado de ID",
        "Motivo de Descarte",
        "Potencia",
        "Unidad",
        "Precio Original",
        "Moneda",
        "Precio USD",
        "Entrega (dias)",
        "Garantia (meses)",
        "Parsed OK",
        "Archivo Fuente",
        "Extracto Fuente",
        "Texto Crudo",
    ]
    disc_rows = [
        [
            q["id"],
            q["supplier_code"] or "SIN_CODIGO",
            q["status"],
            q["duplicate_of_quote_id"],
            q["status_reason"],
            q["power_value"],
            q["power_unit"],
            q["price_amount"],
            q["currency"],
            q["price_usd"],
            q["delivery_days"],
            q["warranty_months"],
            bool(q["parsed_ok"]),
            q["source_file"],
            q["source_excerpt"],
            q["raw_text"],
        ]
        for q in discarded_quotes
    ]
    _write_table(ws_disc, disc_headers, disc_rows, DISCARDED_FILL, status_col_index=3)

    ws_rules = wb.create_sheet(title="Reglas")
    rules_headers = [
        "ID",
        "Nombre",
        "Campo",
        "Operador",
        "Valor",
        "Resultado",
        "Plantilla Motivo",
        "Base",
        "Activa",
        "Creada",
    ]
    rules_rows = [
        [
            r["id"],
            r["name"],
            r["field"],
            r["operator"],
            r["value"],
            r["outcome"],
            r["reason_template"],
            bool(r["is_builtin"]),
            bool(r["active"]),
            r["created_at"],
        ]
        for r in rules
    ]
    _write_table(ws_rules, rules_headers, rules_rows, HEADER_FILL)

    ws_audit = wb.create_sheet(title="Auditoria")
    audit_headers = [
        "ID",
        "Fecha (UTC)",
        "Evento",
        "Quote ID",
        "Rule ID",
        "Resultado",
        "Detalles",
        "Referencia Fuente",
        "Actor",
    ]
    audit_rows = [
        [
            a["id"],
            a["created_at"],
            a["event_type"],
            a["quote_id"],
            a["rule_id"],
            a["outcome"],
            a["details"],
            a["source_reference"] or "",
            a["actor"],
        ]
        for a in audit_events
    ]
    _write_table(ws_audit, audit_headers, audit_rows, HEADER_FILL)

    resolved_path = Path(output_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(resolved_path)

    db.log_event(
        event_type="EXPORT_GENERATED",
        rfq_id=rfq_id,
        outcome="SUCCESS",
        details=(
            f"Archivo XLSX exportado en '{resolved_path}' "
            f"(Comparativo={len(active_quotes)}, Descartadas={len(discarded_quotes)})"
        ),
        source_reference=str(resolved_path),
        actor=actor,
    )

    return {
        "output_path": str(resolved_path),
        "comparativo_count": len(active_quotes),
        "descartadas_count": len(discarded_quotes),
        "reglas_count": len(rules),
        "auditoria_count": len(audit_events),
    }
