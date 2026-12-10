from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from procura_mcp.db import Database
from procura_mcp.drafter import generate_supplier_draft

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Visor de Procura — __TITLE__</title>
  <style>
    :root {
      color-scheme: light dark;
      --bg: #f8fafc;
      --surface: #ffffff;
      --surface-alt: #f1f5f9;
      --text: #0f172a;
      --muted: #475569;
      --border: #cbd5e1;
      --accent: #1d4ed8;
      --ok-bg: #dcfce7;
      --ok-fg: #166534;
      --warn-bg: #fef3c7;
      --warn-fg: #92400e;
      --bad-bg: #fee2e2;
      --bad-fg: #991b1b;
    }

    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #0f172a;
        --surface: #1e293b;
        --surface-alt: #334155;
        --text: #f8fafc;
        --muted: #cbd5e1;
        --border: #475569;
        --accent: #60a5fa;
        --ok-bg: #14532d;
        --ok-fg: #bbf7d0;
        --warn-bg: #78350f;
        --warn-fg: #fde68a;
        --bad-bg: #7f1d1d;
        --bad-fg: #fecaca;
      }
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }

    .page {
      max-inline-size: 1280px;
      margin-inline: auto;
      padding: 1.5rem 1rem 3rem;
    }

    header {
      margin-block-end: 1.5rem;
    }

    h1 {
      margin: 0 0 0.35rem;
      font-size: clamp(1.35rem, 2.5vw, 1.85rem);
    }

    .meta {
      color: var(--muted);
      font-size: 0.92rem;
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem 1.25rem;
    }

    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 0.75rem;
      margin-block: 1.25rem;
    }

    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 0.5rem;
      padding: 0.85rem 1rem;
    }

    .kpi-label {
      font-size: 0.8rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .kpi-value {
      font-size: 1.5rem;
      font-weight: 700;
      margin-block-start: 0.2rem;
    }

    .tablist {
      display: flex;
      overflow-x: auto;
      gap: 0.25rem;
      border-block-end: 1px solid var(--border);
      margin-block-end: 1rem;
      scroll-snap-type: inline proximity;
    }

    [role="tab"] {
      flex: none;
      scroll-snap-align: start;
      position: relative;
      background: transparent;
      border: 0;
      color: var(--muted);
      font: inherit;
      font-weight: 600;
      padding: 0.65rem 1rem;
      cursor: pointer;
    }

    [role="tab"]:hover {
      color: var(--text);
    }

    [role="tab"][aria-selected="true"] {
      color: var(--accent);
    }

    [role="tab"][aria-selected="true"]::after {
      content: "";
      position: absolute;
      inset: auto 0 0;
      border-block-end: 3px solid var(--accent);
    }

    .panel-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 0.5rem;
      padding: 1rem;
    }

    .table-wrapper {
      overflow: auto;
      max-inline-size: 100%;
      max-block-size: min(560px, 75vh);
      container-type: inline-size;
    }

    table {
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      font-size: 0.9rem;
    }

    caption {
      text-align: start;
      font-weight: 600;
      padding-block-end: 0.6rem;
      color: var(--muted);
    }

    thead {
      position: sticky;
      inset-block-start: 0;
      z-index: 2;
    }

    th, td {
      padding: 0.6rem 0.75rem;
      border-block-end: 1px solid var(--border);
      text-align: start;
      vertical-align: top;
    }

    thead th {
      background: var(--surface-alt);
      font-weight: 700;
      white-space: nowrap;
    }

    tbody th {
      position: sticky;
      inset-inline-start: 0;
      background: var(--surface);
      z-index: 1;
      font-weight: 600;
    }

    .badge {
      display: inline-block;
      padding: 0.15rem 0.5rem;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 700;
      white-space: nowrap;
    }

    .badge-ok { background: var(--ok-bg); color: var(--ok-fg); }
    .badge-warn { background: var(--warn-bg); color: var(--warn-fg); }
    .badge-bad { background: var(--bad-bg); color: var(--bad-fg); }

    pre {
      white-space: pre-wrap;
      word-break: break-word;
      background: var(--surface-alt);
      padding: 1rem;
      border-radius: 0.5rem;
      font-size: 0.88rem;
      margin: 0;
    }

    .raw-snippet {
      max-inline-size: 320px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.8rem;
      color: var(--muted);
    }

    @container (width < 600px) {
      table, thead, tbody, tr, th, td {
        display: block;
      }

      thead {
        display: none;
      }

      tr {
        margin-block-end: 1rem;
        border: 1px solid var(--border);
        border-radius: 0.4rem;
        overflow: hidden;
      }

      tbody th {
        position: sticky;
        inset-block-start: 0;
        background: var(--surface-alt);
      }

      td::before {
        content: attr(data-label) ": ";
        font-weight: 700;
        color: var(--muted);
      }
    }
  </style>
</head>
<body>
  <main class="page">
    <header>
      <h1 id="rfq-title">Visor de Procura</h1>
      <div class="meta" id="rfq-meta"></div>
    </header>

    <section class="kpis" id="kpi-grid" aria-label="Resumen de cotizaciones"></section>

    <div class="tablist" role="tablist" aria-label="Secciones de evaluacion">
      <button type="button" role="tab" id="tab-comp" aria-selected="true">Comparativo</button>
      <button type="button" role="tab" id="tab-disc" aria-selected="false">Descartadas y Duplicadas</button>
      <button type="button" role="tab" id="tab-rules" aria-selected="false">Reglas</button>
      <button type="button" role="tab" id="tab-audit" aria-selected="false">Auditoria</button>
      <button type="button" role="tab" id="tab-draft" aria-selected="false">Borrador Proveedor</button>
    </div>

    <section role="tabpanel" id="panel-comp" aria-labelledby="tab-comp" tabindex="0">
      <div class="panel-card">
        <div tabindex="0" role="region" aria-labelledby="cap-comp" class="table-wrapper">
          <table>
            <caption id="cap-comp">Cotizaciones activas evaluadas</caption>
            <thead>
              <tr>
                <th>Proveedor</th>
                <th>ID</th>
                <th>Potencia</th>
                <th>Precio Original</th>
                <th>Precio USD</th>
                <th>Entrega</th>
                <th>Garantia</th>
                <th>Estado</th>
                <th>Observaciones</th>
                <th>Fuente</th>
              </tr>
            </thead>
            <tbody id="tbody-comp"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section role="tabpanel" id="panel-disc" aria-labelledby="tab-disc" hidden>
      <div class="panel-card">
        <div tabindex="0" role="region" aria-labelledby="cap-disc" class="table-wrapper">
          <table>
            <caption id="cap-disc">Cotizaciones conservadas en estado DISCARDED o DUPLICATE</caption>
            <thead>
              <tr>
                <th>Proveedor</th>
                <th>ID</th>
                <th>Estado</th>
                <th>Duplicado de</th>
                <th>Motivo</th>
                <th>Fuente</th>
                <th>Texto Crudo</th>
              </tr>
            </thead>
            <tbody id="tbody-disc"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section role="tabpanel" id="panel-rules" aria-labelledby="tab-rules" hidden>
      <div class="panel-card">
        <div tabindex="0" role="region" aria-labelledby="cap-rules" class="table-wrapper">
          <table>
            <caption id="cap-rules">Reglas deterministas aplicadas</caption>
            <thead>
              <tr>
                <th>Regla</th>
                <th>Campo</th>
                <th>Operador</th>
                <th>Valor</th>
                <th>Resultado</th>
                <th>Tipo</th>
              </tr>
            </thead>
            <tbody id="tbody-rules"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section role="tabpanel" id="panel-audit" aria-labelledby="tab-audit" hidden>
      <div class="panel-card">
        <div tabindex="0" role="region" aria-labelledby="cap-audit" class="table-wrapper">
          <table>
            <caption id="cap-audit">Log cronologico inmutable de auditoria</caption>
            <thead>
              <tr>
                <th>ID</th>
                <th>Fecha (UTC)</th>
                <th>Evento</th>
                <th>Quote</th>
                <th>Resultado</th>
                <th>Detalles</th>
                <th>Actor</th>
              </tr>
            </thead>
            <tbody id="tbody-audit"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section role="tabpanel" id="panel-draft" aria-labelledby="tab-draft" hidden>
      <div class="panel-card">
        <pre id="draft-content"></pre>
      </div>
    </section>
  </main>

  <script id="procura-data" type="application/json">__JSON_DATA__</script>
  <script>
    const data = JSON.parse(document.getElementById("procura-data").textContent);

    function el(tag, text, className) {
      const node = document.createElement(tag);
      if (text !== undefined && text !== null) node.textContent = String(text);
      if (className) node.className = className;
      return node;
    }

    function td(label, text, className) {
      const cell = el("td", text, className);
      cell.setAttribute("data-label", label);
      return cell;
    }

    function statusBadge(status) {
      const span = el("span", status, "badge");
      if (status === "COMPLIANT") span.classList.add("badge-ok");
      else if (status === "NEEDS_CLARIFICATION") span.classList.add("badge-warn");
      else span.classList.add("badge-bad");
      return span;
    }

    document.getElementById("rfq-title").textContent = data.rfq.title;
    const meta = document.getElementById("rfq-meta");
    meta.append(
      el("span", `RFQ ID: ${data.rfq.id}`),
      el("span", `Minimo: ${data.rfq.min_power_value} ${data.rfq.min_power_unit}`),
      el("span", `EUR/USD: ${data.rfq.eur_to_usd_rate}`),
      el("span", `Total cotizaciones: ${data.quotes.length}`)
    );

    const activeQuotes = data.quotes
      .filter((q) => q.status === "COMPLIANT" || q.status === "NEEDS_CLARIFICATION")
      .sort((a, b) => (a.price_usd ?? Infinity) - (b.price_usd ?? Infinity));
    const discardedQuotes = data.quotes.filter(
      (q) => q.status === "DISCARDED" || q.status === "DUPLICATE"
    );
    const compliantCount = data.quotes.filter((q) => q.status === "COMPLIANT").length;
    const clarifCount = data.quotes.filter((q) => q.status === "NEEDS_CLARIFICATION").length;

    const kpiGrid = document.getElementById("kpi-grid");
    const kpis = [
      ["Total Ingresadas", data.quotes.length],
      ["Cumplen (Compliant)", compliantCount],
      ["Requieren Aclaracion", clarifCount],
      ["Descartadas / Duplicadas", discardedQuotes.length],
      ["Eventos Auditoria", data.audit.length]
    ];
    for (const [label, value] of kpis) {
      const card = el("div", null, "kpi");
      card.append(el("div", label, "kpi-label"), el("div", value, "kpi-value"));
      kpiGrid.append(card);
    }

    const tbodyComp = document.getElementById("tbody-comp");
    for (const q of activeQuotes) {
      const tr = document.createElement("tr");
      tr.append(
        el("th", q.supplier_code || "SIN_CODIGO"),
        td("ID", q.id),
        td("Potencia", q.power_value !== null ? `${q.power_value} ${q.power_unit || ""}` : "N/A"),
        td("Precio Original", q.price_amount !== null ? `${Number(q.price_amount).toLocaleString()} ${q.currency || ""}` : "N/A"),
        td("Precio USD", q.price_usd !== null ? `$${Number(q.price_usd).toLocaleString()}` : "N/A"),
        td("Entrega", q.delivery_days !== null ? `${q.delivery_days} d` : "N/A"),
        td("Garantia", q.warranty_months !== null ? `${q.warranty_months} m` : "N/A")
      );
      const stCell = td("Estado", null);
      stCell.append(statusBadge(q.status));
      tr.append(
        stCell,
        td("Observaciones", q.status_reason || ""),
        td("Fuente", q.source_excerpt || q.source_file)
      );
      tbodyComp.append(tr);
    }

    const tbodyDisc = document.getElementById("tbody-disc");
    for (const q of discardedQuotes) {
      const tr = document.createElement("tr");
      tr.append(
        el("th", q.supplier_code || "SIN_CODIGO"),
        td("ID", q.id)
      );
      const stCell = td("Estado", null);
      stCell.append(statusBadge(q.status));
      tr.append(
        stCell,
        td("Duplicado de", q.duplicate_of_quote_id ?? "-"),
        td("Motivo", q.status_reason || ""),
        td("Fuente", q.source_excerpt || q.source_file),
        td("Texto Crudo", q.raw_text, "raw-snippet")
      );
      tbodyDisc.append(tr);
    }

    const tbodyRules = document.getElementById("tbody-rules");
    for (const r of data.rules) {
      const tr = document.createElement("tr");
      tr.append(
        el("th", r.name),
        td("Campo", r.field),
        td("Operador", r.operator),
        td("Valor", r.value || "-"),
        td("Resultado", r.outcome),
        td("Tipo", r.is_builtin ? "Base" : "Personalizada")
      );
      tbodyRules.append(tr);
    }

    const tbodyAudit = document.getElementById("tbody-audit");
    for (const a of data.audit) {
      const tr = document.createElement("tr");
      tr.append(
        el("th", a.id),
        td("Fecha (UTC)", a.created_at),
        td("Evento", a.event_type),
        td("Quote", a.quote_id ?? "-"),
        td("Resultado", a.outcome || "-"),
        td("Detalles", a.details || ""),
        td("Actor", a.actor)
      );
      tbodyAudit.append(tr);
    }

    document.getElementById("draft-content").textContent = data.draft_md;

    const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
    const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

    function selectTab(targetTab) {
      for (const tab of tabs) {
        const selected = tab === targetTab;
        tab.setAttribute("aria-selected", String(selected));
      }
      for (const panel of panels) {
        const match = panel.getAttribute("aria-labelledby") === targetTab.id;
        panel.hidden = !match;
        if (match) panel.setAttribute("tabindex", "0");
        else panel.removeAttribute("tabindex");
      }
      targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    for (const tab of tabs) {
      tab.addEventListener("click", () => selectTab(tab));
      tab.addEventListener("keydown", (event) => {
        const index = tabs.indexOf(tab);
        if (event.key === "ArrowRight") {
          const next = tabs[(index + 1) % tabs.length];
          next.focus();
          selectTab(next);
        } else if (event.key === "ArrowLeft") {
          const prev = tabs[(index - 1 + tabs.length) % tabs.length];
          prev.focus();
          selectTab(prev);
        }
      });
    }
  </script>
</body>
</html>
"""


def export_html_viewer(
    db: Database,
    rfq_id: int,
    output_path: str | Path,
) -> dict[str, Any]:
    rfq = db.get_rfq(rfq_id)
    quotes = db.get_quotes(rfq_id)
    rules = db.get_rules(rfq_id, active_only=False)
    audit = db.get_audit_trail(rfq_id)
    draft_res = generate_supplier_draft(db, rfq_id, actor="html_viewer_export")

    payload = {
        "rfq": rfq,
        "quotes": quotes,
        "rules": rules,
        "audit": audit,
        "draft_md": draft_res["supplier_draft_md"],
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = (
        HTML_TEMPLATE.replace("__TITLE__", str(rfq["title"]))
        .replace("__JSON_DATA__", safe_json)
    )

    resolved_path = Path(output_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_path.write_text(html, encoding="utf-8")

    return {
        "output_path": str(resolved_path),
        "quotes_count": len(quotes),
    }
