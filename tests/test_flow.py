from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from openpyxl import load_workbook

from procura_mcp.db import Database
from procura_mcp.drafter import generate_supplier_draft
from procura_mcp.exporter import export_comparison_sheet
from procura_mcp.rules import add_rule, create_rfq, evaluate_rfq, ingest_quote, list_rules
from procura_mcp.viewer import export_html_viewer


def test_full_procurement_flow(tmp_path: Path) -> None:
    db_path = tmp_path / "test_procura.db"
    xlsx_path = tmp_path / "comparativo.xlsx"
    db = Database(db_path)

    rfq = create_rfq(
        db=db,
        title="Grupo Electrogeno 1200 kW COP",
        min_power_kw_cop=1200.0,
        eur_to_usd_rate=1.10,
    )
    rfq_id = int(rfq["id"])

    q_a = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="A",
        power_value=1250.0,
        power_unit="kW COP",
        price_amount=285000.0,
        currency="USD",
        delivery_days=45,
        warranty_months=24,
        raw_text="Proveedor A: 1250 kW COP, 285000 USD, 45 dias, 24 meses garantia",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion A (Proveedor A)",
        parsed_ok=True,
    )

    q_b = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="B",
        power_value=1500.0,
        power_unit="kVA PRP",
        price_amount=240000.0,
        currency="EUR",
        delivery_days=60,
        warranty_months=None,
        raw_text="Proveedor B: 1500 kVA PRP, 240000 EUR, 60 dias, sin garantia",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion B (Proveedor B)",
        parsed_ok=True,
    )

    q_c = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="C",
        power_value=1300.0,
        power_unit="kW COP",
        price_amount=295000.0,
        currency="USD",
        delivery_days=30,
        warranty_months=None,
        raw_text="Proveedor C: 1300 kW COP, 295000 USD, 30 dias, sin garantia",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion C (Proveedor C)",
        parsed_ok=True,
    )

    q_a2 = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="A2",
        power_value=1250.0,
        power_unit="kW COP",
        price_amount=285000.0,
        currency="USD",
        delivery_days=45,
        warranty_months=24,
        raw_text="Proveedor A2: Reenvio identico a Proveedor A",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion A2 (Reenvio Proveedor A)",
        parsed_ok=True,
    )

    q_d = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="D",
        raw_text="[ADJUNTO_CORRUPTO] ###??? oferta generador s/n ###",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion D (Archivo mal formado)",
        parsed_ok=False,
        ingest_notes="Formato corrupto sin campos estructurados",
    )

    assert len(db.get_quotes(rfq_id)) == 5
    assert q_a["status"] == "INGESTED"
    assert q_d["status"] == "INGESTED"

    add_rule(
        db=db,
        rfq_id=rfq_id,
        name="plazo_entrega_largo",
        field="delivery_days",
        operator="gt",
        value="55",
        outcome="FLAG",
        reason="Plazo de entrega ({delivery_days} dias) supera objetivo de 55 dias",
    )

    active_rules = list_rules(db, rfq_id)
    assert len(active_rules) == 6

    eval_result = evaluate_rfq(db, rfq_id)
    assert eval_result["total_quotes"] == 5
    assert eval_result["summary"] == {
        "COMPLIANT": 1,
        "NEEDS_CLARIFICATION": 2,
        "DISCARDED": 1,
        "DUPLICATE": 1,
    }

    by_id = {q["id"]: q for q in eval_result["quotes"]}
    assert by_id[q_a["id"]]["status"] == "COMPLIANT"
    assert by_id[q_a["id"]]["price_usd"] == 285000.0

    assert by_id[q_b["id"]]["status"] == "NEEDS_CLARIFICATION"
    assert by_id[q_b["id"]]["price_usd"] == 264000.0
    assert "warranty_months" in by_id[q_b["id"]]["missing_fields"]
    assert "kVA PRP" in by_id[q_b["id"]]["status_reason"]
    assert "[FLAG]" in by_id[q_b["id"]]["status_reason"]

    assert by_id[q_c["id"]]["status"] == "NEEDS_CLARIFICATION"
    assert by_id[q_c["id"]]["price_usd"] == 295000.0
    assert "warranty_months" in by_id[q_c["id"]]["missing_fields"]

    assert by_id[q_a2["id"]]["status"] == "DUPLICATE"
    assert by_id[q_a2["id"]]["duplicate_of_quote_id"] == q_a["id"]

    assert by_id[q_d["id"]]["status"] == "DISCARDED"
    assert "Formato corrupto" in by_id[q_d["id"]]["status_reason"]

    export_info = export_comparison_sheet(db, rfq_id, xlsx_path)
    assert export_info["comparativo_count"] == 3
    assert export_info["descartadas_count"] == 2
    assert xlsx_path.exists()

    wb = load_workbook(xlsx_path)
    assert wb.sheetnames == ["Comparativo", "Descartadas", "Reglas", "Auditoria"]

    comp_suppliers = [wb["Comparativo"].cell(row=r, column=2).value for r in range(2, 5)]
    assert comp_suppliers == ["B", "A", "C"]

    disc_suppliers = [wb["Descartadas"].cell(row=r, column=2).value for r in range(2, 4)]
    assert disc_suppliers == ["A2", "D"]

    draft_res = generate_supplier_draft(db, rfq_id)
    assert draft_res["draft_status"] == "DRAFT"
    assert draft_res["clarification_suppliers"] == ["B", "C"]
    assert "kW COP" in draft_res["supplier_draft_md"]
    assert "garantia" in draft_res["supplier_draft_md"].lower()
    assert "Descartadas y Duplicadas" in draft_res["comparison_report_md"]

    html_path = tmp_path / "visor.html"
    html_info = export_html_viewer(db, rfq_id, html_path)
    assert html_info["quotes_count"] == 5
    html_text = html_path.read_text(encoding="utf-8")
    assert "procura-data" in html_text
    assert "NEEDS_CLARIFICATION" in html_text

    events = {e["event_type"] for e in db.get_audit_trail(rfq_id)}
    assert {
        "RFQ_CREATED",
        "QUOTE_INGESTED",
        "RULE_ADDED",
        "DUPLICATE_DETECTED",
        "RULE_TRIGGERED",
        "STATUS_CHANGED",
        "EXPORT_GENERATED",
        "DRAFT_GENERATED",
    }.issubset(events)

    with pytest.raises(sqlite3.DatabaseError):
        with db.connect() as conn:
            conn.execute("DELETE FROM quotes WHERE id = ?", (q_d["id"],))

    with pytest.raises(sqlite3.DatabaseError):
        with db.connect() as conn:
            conn.execute("DELETE FROM audit_log")


def test_below_min_power_is_discarded(tmp_path: Path) -> None:
    db = Database(tmp_path / "min_power.db")
    rfq = create_rfq(db, title="RFQ Potencia Minima", min_power_kw_cop=1200.0)
    rfq_id = int(rfq["id"])

    q_low = ingest_quote(
        db=db,
        rfq_id=rfq_id,
        supplier_code="E",
        power_value=1000.0,
        power_unit="kW COP",
        price_amount=210000.0,
        currency="USD",
        delivery_days=30,
        warranty_months=24,
        raw_text="Proveedor E: 1000 kW COP",
        source_file="data/cotizaciones.md",
        source_excerpt="## Cotizacion E",
    )

    result = evaluate_rfq(db, rfq_id)
    assert result["quotes"][0]["id"] == q_low["id"]
    assert result["quotes"][0]["status"] == "DISCARDED"
    assert "inferior al minimo" in result["quotes"][0]["status_reason"]
