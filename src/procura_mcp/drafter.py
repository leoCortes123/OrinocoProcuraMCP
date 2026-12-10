from __future__ import annotations

from typing import Any

from procura_mcp.db import Database


def _format_money(amount: float | None, currency: str | None) -> str:
    if amount is None:
        return "N/A"
    suffix = f" {currency}" if currency else ""
    return f"{amount:,.2f}{suffix}"


def generate_supplier_draft(
    db: Database,
    rfq_id: int,
    actor: str = "system",
) -> dict[str, Any]:
    rfq = db.get_rfq(rfq_id)
    quotes = db.get_quotes(rfq_id)

    active_quotes = [q for q in quotes if q["status"] in {"COMPLIANT", "NEEDS_CLARIFICATION"}]
    active_quotes.sort(key=lambda q: (q["price_usd"] is None, q["price_usd"] or 0.0, q["id"]))
    discarded_quotes = [q for q in quotes if q["status"] in {"DISCARDED", "DUPLICATE"}]
    clarification_quotes = [q for q in quotes if q["status"] == "NEEDS_CLARIFICATION"]

    report_lines = [
        f"# Reporte Comparativo de Procura: {rfq['title']}",
        "",
        f"- **RFQ ID:** {rfq['id']}",
        f"- **Requisito minimo de potencia:** {rfq['min_power_value']} {rfq['min_power_unit']}",
        f"- **Tasa de conversion EUR -> USD:** {rfq['eur_to_usd_rate']}",
        f"- **Total cotizaciones ingresadas:** {len(quotes)}",
        "",
        "## Cotizaciones Activas (Comparativo)",
        "",
        "| ID | Proveedor | Potencia | Precio Original | Precio USD | Entrega | Garantia | Estado | Observaciones | Fuente |",
        "|---:|---|---|---:|---:|---:|---:|---|---|---|",
    ]

    for q in active_quotes:
        power_str = f"{q['power_value']} {q['power_unit'] or ''}".strip() if q["power_value"] is not None else "N/A"
        orig_price = _format_money(q["price_amount"], q["currency"])
        usd_price = f"${q['price_usd']:,.2f}" if q["price_usd"] is not None else "N/A"
        delivery = f"{q['delivery_days']} d" if q["delivery_days"] is not None else "N/A"
        warranty = f"{q['warranty_months']} m" if q["warranty_months"] is not None else "N/A"
        source_ref = f"{q['source_file']} ({q['source_excerpt']})"
        report_lines.append(
            f"| {q['id']} | {q['supplier_code'] or 'SIN_CODIGO'} | {power_str} | {orig_price} | "
            f"{usd_price} | {delivery} | {warranty} | {q['status']} | {q['status_reason']} | {source_ref} |"
        )

    if not active_quotes:
        report_lines.append("| - | - | - | - | - | - | - | - | Sin cotizaciones activas | - |")

    report_lines.extend(
        [
            "",
            "## Cotizaciones Descartadas y Duplicadas (Trazabilidad)",
            "",
            "| ID | Proveedor | Estado | Duplicado de | Motivo | Fuente |",
            "|---:|---|---|---:|---|---|",
        ]
    )

    for q in discarded_quotes:
        dup_of = str(q["duplicate_of_quote_id"]) if q["duplicate_of_quote_id"] is not None else "-"
        source_ref = f"{q['source_file']} ({q['source_excerpt']})"
        report_lines.append(
            f"| {q['id']} | {q['supplier_code'] or 'SIN_CODIGO'} | {q['status']} | "
            f"{dup_of} | {q['status_reason']} | {source_ref} |"
        )

    if not discarded_quotes:
        report_lines.append("| - | - | - | - | Sin cotizaciones descartadas ni duplicadas | - |")

    draft_lines = [
        f"# Borrador de Consulta a Proveedores — {rfq['title']}",
        "",
        "**Estado:** `DRAFT` (sin envio automatico)",
        "",
    ]

    if not clarification_quotes:
        draft_lines.append("No hay proveedores que requieran aclaraciones en este momento.")
    else:
        for q in clarification_quotes:
            supplier = q["supplier_code"] or f"Proveedor ID {q['id']}"
            requests: list[str] = []
            if q["warranty_months"] is None:
                requests.append("Confirmar periodo de garantia tecnica en meses (warranty_months).")
            if q["power_unit"] and q["power_unit"] != rfq["min_power_unit"]:
                requests.append(
                    f"Confirmar potencia continua equivalente expresada en {rfq['min_power_unit']} "
                    f"(oferta recibida en {q['power_value']} {q['power_unit']}; no se asume equivalencia directa)."
                )
            if not requests and q["status_reason"]:
                requests.append(f"Aclarar observacion: {q['status_reason']}")

            draft_lines.extend(
                [
                    f"## Para: {supplier} (Cotizacion ID {q['id']})",
                    f"**Asunto:** Solicitud de aclaracion tecnica y comercial — {rfq['title']}",
                    "",
                    f"Estimado equipo de {supplier},",
                    "",
                    "Gracias por su cotizacion recibida. Para completar la evaluacion comparativa, "
                    "agradecemos confirmar formalmente los siguientes puntos:",
                    "",
                ]
            )
            for idx, req in enumerate(requests, start=1):
                draft_lines.append(f"{idx}. {req}")
            draft_lines.extend(
                [
                    "",
                    f"Referencia interna: `{q['source_file']}` — `{q['source_excerpt']}`.",
                    "",
                    "Quedamos atentos a su respuesta.",
                    "",
                ]
            )

    comparison_report_md = "\n".join(report_lines)
    supplier_draft_md = "\n".join(draft_lines)

    db.log_event(
        event_type="DRAFT_GENERATED",
        rfq_id=rfq_id,
        outcome="DRAFT",
        details=f"Reporte comparativo y borrador generados para {len(clarification_quotes)} proveedor(es)",
        actor=actor,
    )

    return {
        "rfq_id": rfq_id,
        "draft_status": "DRAFT",
        "clarification_suppliers": [q["supplier_code"] or str(q["id"]) for q in clarification_quotes],
        "comparison_report_md": comparison_report_md,
        "supplier_draft_md": supplier_draft_md,
    }
