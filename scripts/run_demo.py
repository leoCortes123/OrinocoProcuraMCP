from __future__ import annotations

import re
from pathlib import Path

from procura_mcp.db import Database
from procura_mcp.drafter import generate_supplier_draft
from procura_mcp.exporter import export_comparison_sheet
from procura_mcp.rules import add_rule, create_rfq, evaluate_rfq, ingest_quote
from procura_mcp.viewer import export_html_viewer


def parse_markdown_quotes(md_path: Path) -> list[dict[str, object]]:
    content = md_path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## ", content)
    parsed: list[dict[str, object]] = []

    for section in sections[1:]:
        lines = [line.strip() for line in section.splitlines() if line.strip()]
        if not lines:
            continue
        heading = f"## {lines[0]}"
        raw_text = "\n".join(lines)

        supplier_match = re.search(r"\*\*Proveedor:\*\*\s*(.+)", section)
        power_match = re.search(r"\*\*Potencia:\*\*\s*([\d.]+)\s+(.+)", section)
        price_match = re.search(r"\*\*Precio:\*\*\s*([\d.]+)\s+([A-Za-z]+)", section)
        delivery_match = re.search(r"\*\*Plazo de entrega:\*\*\s*(\d+)", section)
        warranty_match = re.search(r"\*\*Garantía:\*\*\s*(\d+)", section)

        supplier_code = supplier_match.group(1).strip() if supplier_match else None
        is_structured = power_match is not None and price_match is not None

        parsed.append(
            {
                "supplier_code": supplier_code,
                "power_value": float(power_match.group(1)) if power_match else None,
                "power_unit": power_match.group(2).strip() if power_match else None,
                "price_amount": float(price_match.group(1)) if price_match else None,
                "currency": price_match.group(2).strip().upper() if price_match else None,
                "delivery_days": int(delivery_match.group(1)) if delivery_match else None,
                "warranty_months": int(warranty_match.group(1)) if warranty_match else None,
                "raw_text": raw_text,
                "source_file": str(md_path),
                "source_excerpt": heading,
                "parsed_ok": is_structured,
                "ingest_notes": None if is_structured else "Bloque sin campos tecnicos o comerciales estructurados",
            }
        )

    return parsed


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    md_path = project_root / "data" / "cotizaciones.md"
    output_dir = project_root / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    db_path = output_dir / "procura.db"
    if db_path.exists():
        db_path.unlink()

    db = Database(db_path)
    rfq = create_rfq(
        db=db,
        title="Grupo Electrogeno 1200 kW COP - Demo",
        min_power_kw_cop=1200.0,
        eur_to_usd_rate=1.10,
        actor="demo_runner",
    )
    rfq_id = int(rfq["id"])

    for item in parse_markdown_quotes(md_path):
        ingest_quote(
            db=db,
            rfq_id=rfq_id,
            raw_text=str(item["raw_text"]),
            source_file=str(item["source_file"]),
            source_excerpt=str(item["source_excerpt"]),
            supplier_code=item["supplier_code"] if isinstance(item["supplier_code"], str) else None,
            power_value=item["power_value"] if isinstance(item["power_value"], float) else None,
            power_unit=item["power_unit"] if isinstance(item["power_unit"], str) else None,
            price_amount=item["price_amount"] if isinstance(item["price_amount"], float) else None,
            currency=item["currency"] if isinstance(item["currency"], str) else None,
            delivery_days=item["delivery_days"] if isinstance(item["delivery_days"], int) else None,
            warranty_months=item["warranty_months"] if isinstance(item["warranty_months"], int) else None,
            parsed_ok=bool(item["parsed_ok"]),
            ingest_notes=item["ingest_notes"] if isinstance(item["ingest_notes"], str) else None,
            actor="demo_runner",
        )

    add_rule(
        db=db,
        rfq_id=rfq_id,
        name="plazo_entrega_objetivo",
        field="delivery_days",
        operator="gt",
        value="55",
        outcome="FLAG",
        reason="Plazo de entrega ({delivery_days} dias) excede objetivo de 55 dias",
        actor="human_verifier",
    )

    eval_summary = evaluate_rfq(db=db, rfq_id=rfq_id, actor="demo_runner")

    xlsx_path = output_dir / "comparativo_procura.xlsx"
    export_info = export_comparison_sheet(db=db, rfq_id=rfq_id, output_path=xlsx_path, actor="demo_runner")

    draft_res = generate_supplier_draft(db=db, rfq_id=rfq_id, actor="demo_runner")
    report_path = output_dir / "reporte_comparativo.md"
    draft_path = output_dir / "borrador_proveedor.md"
    report_path.write_text(str(draft_res["comparison_report_md"]), encoding="utf-8")
    draft_path.write_text(str(draft_res["supplier_draft_md"]), encoding="utf-8")

    html_path = output_dir / "visor_procura.html"
    export_html_viewer(db=db, rfq_id=rfq_id, output_path=html_path)

    print(f"RFQ creada: {rfq['title']} (ID={rfq_id})")
    print(f"Resumen evaluacion: {eval_summary['summary']}")
    print(f"Base de datos: {db_path}")
    print(f"Excel generado: {export_info['output_path']}")
    print(f"Reporte generado: {report_path}")
    print(f"Borrador generado: {draft_path}")
    print(f"Visor HTML generado: {html_path}")


if __name__ == "__main__":
    main()
