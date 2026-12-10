from __future__ import annotations

import hashlib
import json
from typing import Any

from procura_mcp.db import Database, utc_now_iso

SUPPORTED_OPERATORS = frozenset({"lt", "lte", "gt", "gte", "eq", "neq", "missing", "in", "not_in"})
SUPPORTED_OUTCOMES = frozenset({"DISCARDED", "NEEDS_CLARIFICATION", "FLAG"})
ALLOWED_RULE_FIELDS = frozenset(
    {
        "supplier_code",
        "power_value",
        "power_unit",
        "price_amount",
        "currency",
        "price_usd",
        "delivery_days",
        "warranty_months",
    }
)
TRACKED_FIELDS = (
    "power_value",
    "power_unit",
    "price_amount",
    "currency",
    "delivery_days",
    "warranty_months",
)
OUTCOME_PRIORITY = {"FLAG": 1, "NEEDS_CLARIFICATION": 2, "DISCARDED": 3}


class _SafeFormatDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "N/A"


def compute_content_hash(
    parsed_ok: bool,
    raw_text: str,
    power_value: float | None,
    power_unit: str | None,
    price_amount: float | None,
    currency: str | None,
    delivery_days: int | None,
    warranty_months: int | None,
) -> str:
    if parsed_ok:
        payload = json.dumps(
            {
                "power_value": power_value,
                "power_unit": power_unit.strip().upper() if power_unit else None,
                "price_amount": price_amount,
                "currency": currency.strip().upper() if currency else None,
                "delivery_days": delivery_days,
                "warranty_months": warranty_months,
            },
            sort_keys=True,
        )
    else:
        payload = " ".join(raw_text.split()).lower()
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_rfq(
    db: Database,
    title: str,
    min_power_kw_cop: float = 1200.0,
    eur_to_usd_rate: float = 1.10,
    actor: str = "agent",
) -> dict[str, Any]:
    if min_power_kw_cop <= 0:
        raise ValueError("min_power_kw_cop must be positive")
    if eur_to_usd_rate <= 0:
        raise ValueError("eur_to_usd_rate must be positive")

    created_at = utc_now_iso()
    rfq_id = db.execute_insert(
        """
        INSERT INTO rfqs (title, min_power_value, min_power_unit, eur_to_usd_rate, created_at)
        VALUES (?, ?, 'kW COP', ?, ?)
        """,
        (title, min_power_kw_cop, eur_to_usd_rate, created_at),
    )

    db.log_event(
        event_type="RFQ_CREATED",
        rfq_id=rfq_id,
        outcome="CREATED",
        details=f"RFQ '{title}' creada (min={min_power_kw_cop} kW COP, EUR/USD={eur_to_usd_rate})",
        actor=actor,
    )

    builtin_rules = [
        (
            "missing_power",
            "power_value",
            "missing",
            "",
            "DISCARDED",
            "Falta especificar potencia (power_value)",
        ),
        (
            "missing_price",
            "price_amount",
            "missing",
            "",
            "DISCARDED",
            "Falta especificar precio (price_amount)",
        ),
        (
            "missing_warranty",
            "warranty_months",
            "missing",
            "",
            "NEEDS_CLARIFICATION",
            "Falta especificar garantia (warranty_months)",
        ),
        (
            "incompatible_power_unit",
            "power_unit",
            "neq",
            "kW COP",
            "NEEDS_CLARIFICATION",
            "Unidad de potencia incompatible ({power_unit}); no equivale a kW COP y requiere confirmacion",
        ),
        (
            "below_min_power",
            "power_value",
            "lt",
            str(min_power_kw_cop),
            "DISCARDED",
            "Potencia ({power_value} {power_unit}) inferior al minimo requerido ({rule_value} kW COP)",
        ),
    ]

    for name, field, operator, value, outcome, reason_template in builtin_rules:
        rule_id = db.execute_insert(
            """
            INSERT INTO rules (
                rfq_id, name, field, operator, value, outcome, reason_template, is_builtin, active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
            """,
            (rfq_id, name, field, operator, value, outcome, reason_template, created_at),
        )
        db.log_event(
            event_type="RULE_ADDED",
            rfq_id=rfq_id,
            rule_id=rule_id,
            outcome=outcome,
            details=f"Regla base '{name}' ({field} {operator} {value})",
            actor="system",
        )

    return db.get_rfq(rfq_id)


def ingest_quote(
    db: Database,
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
    actor: str = "agent",
) -> dict[str, Any]:
    db.get_rfq(rfq_id)
    normalized_currency = currency.strip().upper() if currency else None
    normalized_unit = power_unit.strip() if power_unit else None
    normalized_supplier = supplier_code.strip() if supplier_code else None
    content_hash = compute_content_hash(
        parsed_ok=parsed_ok,
        raw_text=raw_text,
        power_value=power_value,
        power_unit=normalized_unit,
        price_amount=price_amount,
        currency=normalized_currency,
        delivery_days=delivery_days,
        warranty_months=warranty_months,
    )

    quote_id = db.execute_insert(
        """
        INSERT INTO quotes (
            rfq_id, supplier_code, power_value, power_unit, price_amount, currency,
            delivery_days, warranty_months, raw_text, content_hash, source_file,
            source_excerpt, parsed_ok, ingest_notes, created_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'INGESTED')
        """,
        (
            rfq_id,
            normalized_supplier,
            power_value,
            normalized_unit,
            price_amount,
            normalized_currency,
            delivery_days,
            warranty_months,
            raw_text,
            content_hash,
            source_file,
            source_excerpt,
            1 if parsed_ok else 0,
            ingest_notes,
            utc_now_iso(),
        ),
    )

    source_ref = f"{source_file} :: {source_excerpt}"
    db.log_event(
        event_type="QUOTE_INGESTED",
        rfq_id=rfq_id,
        quote_id=quote_id,
        outcome="INGESTED",
        details=(
            f"Cotizacion ingresada (proveedor={normalized_supplier or 'DESCONOCIDO'}, "
            f"parsed_ok={parsed_ok}, hash={content_hash[:12]})"
        ),
        source_reference=source_ref,
        actor=actor,
    )

    quote = db.fetch_one("SELECT * FROM quotes WHERE id = ?", (quote_id,))
    if quote is None:
        raise RuntimeError("Inserted quote could not be retrieved")
    return quote


def add_rule(
    db: Database,
    rfq_id: int,
    name: str,
    field: str,
    operator: str,
    value: str,
    outcome: str,
    reason: str,
    actor: str = "human_verifier",
) -> dict[str, Any]:
    db.get_rfq(rfq_id)
    if field not in ALLOWED_RULE_FIELDS:
        raise ValueError(f"Unsupported field '{field}'. Allowed: {sorted(ALLOWED_RULE_FIELDS)}")
    if operator not in SUPPORTED_OPERATORS:
        raise ValueError(f"Unsupported operator '{operator}'. Allowed: {sorted(SUPPORTED_OPERATORS)}")
    if outcome not in SUPPORTED_OUTCOMES:
        raise ValueError(f"Unsupported outcome '{outcome}'. Allowed: {sorted(SUPPORTED_OUTCOMES)}")

    rule_id = db.execute_insert(
        """
        INSERT INTO rules (
            rfq_id, name, field, operator, value, outcome, reason_template, is_builtin, active, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, ?)
        """,
        (rfq_id, name, field, operator, value, outcome, reason, utc_now_iso()),
    )

    db.log_event(
        event_type="RULE_ADDED",
        rfq_id=rfq_id,
        rule_id=rule_id,
        outcome=outcome,
        details=f"Regla personalizada '{name}' ({field} {operator} {value}) -> {outcome}",
        actor=actor,
    )

    rule = db.fetch_one("SELECT * FROM rules WHERE id = ?", (rule_id,))
    if rule is None:
        raise RuntimeError("Inserted rule could not be retrieved")
    return rule


def list_rules(db: Database, rfq_id: int, active_only: bool = True) -> list[dict[str, Any]]:
    db.get_rfq(rfq_id)
    return db.get_rules(rfq_id, active_only=active_only)


def _evaluate_condition(quote_val: Any, operator: str, rule_val: str) -> bool:
    is_missing = quote_val is None or (isinstance(quote_val, str) and quote_val.strip() == "")
    if operator == "missing":
        return is_missing
    if is_missing:
        return False

    if operator in {"lt", "lte", "gt", "gte"}:
        left = float(quote_val)
        right = float(rule_val)
        if operator == "lt":
            return left < right
        if operator == "lte":
            return left <= right
        if operator == "gt":
            return left > right
        return left >= right

    left_str = str(quote_val).strip().lower()
    right_str = rule_val.strip().lower()
    if operator == "eq":
        return left_str == right_str
    if operator == "neq":
        return left_str != right_str

    options = {item.strip().lower() for item in rule_val.split(",") if item.strip()}
    if operator == "in":
        return left_str in options
    if operator == "not_in":
        return left_str not in options
    return False


def _convert_price_to_usd(
    price_amount: float | None,
    currency: str | None,
    eur_to_usd_rate: float,
) -> tuple[float | None, str | None]:
    if price_amount is None or not currency:
        return None, None
    upper_currency = currency.strip().upper()
    if upper_currency == "USD":
        return round(float(price_amount), 2), None
    if upper_currency == "EUR":
        return round(float(price_amount) * eur_to_usd_rate, 2), None
    return None, f"Moneda no soportada para conversion automatica: {upper_currency}"


def _format_reason(rule: dict[str, Any], quote: dict[str, Any]) -> str:
    context = _SafeFormatDict(quote)
    context["rule_value"] = rule["value"]
    context["rule_name"] = rule["name"]
    return str(rule["reason_template"]).format_map(context)


def _collect_missing_fields(quote: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for field in TRACKED_FIELDS:
        val = quote.get(field)
        if val is None or (isinstance(val, str) and val.strip() == ""):
            missing.append(field)
    return missing


def evaluate_rfq(db: Database, rfq_id: int, actor: str = "system") -> dict[str, Any]:
    rfq = db.get_rfq(rfq_id)
    quotes = db.get_quotes(rfq_id)
    rules = db.get_rules(rfq_id, active_only=True)
    eur_to_usd_rate = float(rfq["eur_to_usd_rate"])

    seen_hashes: dict[str, dict[str, Any]] = {}
    counts: dict[str, int] = {
        "COMPLIANT": 0,
        "NEEDS_CLARIFICATION": 0,
        "DISCARDED": 0,
        "DUPLICATE": 0,
    }
    evaluated_quotes: list[dict[str, Any]] = []

    for quote in quotes:
        quote_id = int(quote["id"])
        source_ref = f"{quote['source_file']} :: {quote['source_excerpt']}"
        missing_fields = _collect_missing_fields(quote)
        missing_str = ", ".join(missing_fields) if missing_fields else None
        evaluated_at = utc_now_iso()

        if not bool(quote["parsed_ok"]):
            reason = quote["ingest_notes"] or "Cotizacion mal formada o sin estructura procesable"
            db.execute_update(
                """
                UPDATE quotes
                SET price_usd = NULL,
                    status = 'DISCARDED',
                    status_reason = ?,
                    duplicate_of_quote_id = NULL,
                    missing_fields = ?,
                    evaluated_at = ?
                WHERE id = ?
                """,
                (reason, missing_str, evaluated_at, quote_id),
            )
            db.log_event(
                event_type="STATUS_CHANGED",
                rfq_id=rfq_id,
                quote_id=quote_id,
                outcome="DISCARDED",
                details=reason,
                source_reference=source_ref,
                actor=actor,
            )
            counts["DISCARDED"] += 1
            updated = db.fetch_one("SELECT * FROM quotes WHERE id = ?", (quote_id,))
            if updated:
                evaluated_quotes.append(updated)
            continue

        content_hash = str(quote["content_hash"])
        if content_hash in seen_hashes:
            original = seen_hashes[content_hash]
            price_usd, _ = _convert_price_to_usd(
                quote["price_amount"],
                quote["currency"],
                eur_to_usd_rate,
            )
            reason = (
                f"Duplicado exacto de cotizacion ID {original['id']} "
                f"({original['supplier_code'] or 'SIN_CODIGO'})"
            )
            db.execute_update(
                """
                UPDATE quotes
                SET price_usd = ?,
                    status = 'DUPLICATE',
                    status_reason = ?,
                    duplicate_of_quote_id = ?,
                    missing_fields = ?,
                    evaluated_at = ?
                WHERE id = ?
                """,
                (price_usd, reason, original["id"], missing_str, evaluated_at, quote_id),
            )
            db.log_event(
                event_type="DUPLICATE_DETECTED",
                rfq_id=rfq_id,
                quote_id=quote_id,
                outcome="DUPLICATE",
                details=reason,
                source_reference=source_ref,
                actor=actor,
            )
            db.log_event(
                event_type="STATUS_CHANGED",
                rfq_id=rfq_id,
                quote_id=quote_id,
                outcome="DUPLICATE",
                details=reason,
                source_reference=source_ref,
                actor=actor,
            )
            counts["DUPLICATE"] += 1
            updated = db.fetch_one("SELECT * FROM quotes WHERE id = ?", (quote_id,))
            if updated:
                evaluated_quotes.append(updated)
            continue

        seen_hashes[content_hash] = quote
        price_usd, currency_error = _convert_price_to_usd(
            quote["price_amount"],
            quote["currency"],
            eur_to_usd_rate,
        )
        enriched_quote = dict(quote)
        enriched_quote["price_usd"] = price_usd

        reasons: list[str] = []
        highest_priority = 0
        final_status = "COMPLIANT"

        if currency_error:
            reasons.append(currency_error)
            highest_priority = OUTCOME_PRIORITY["NEEDS_CLARIFICATION"]
            final_status = "NEEDS_CLARIFICATION"

        for rule in rules:
            field_name = str(rule["field"])
            if _evaluate_condition(enriched_quote.get(field_name), str(rule["operator"]), str(rule["value"])):
                rule_outcome = str(rule["outcome"])
                rendered_reason = _format_reason(rule, enriched_quote)
                if rule_outcome == "FLAG":
                    reasons.append(f"[FLAG] {rendered_reason}")
                else:
                    reasons.append(rendered_reason)
                priority = OUTCOME_PRIORITY[rule_outcome]
                if priority > highest_priority:
                    highest_priority = priority
                    if rule_outcome in {"DISCARDED", "NEEDS_CLARIFICATION"}:
                        final_status = rule_outcome

        status_reason = "; ".join(reasons) if reasons else "Cumple requisitos tecnicos y comerciales"

        for rule in rules:
            field_name = str(rule["field"])
            if _evaluate_condition(enriched_quote.get(field_name), str(rule["operator"]), str(rule["value"])):
                db.log_event(
                    event_type="RULE_TRIGGERED",
                    rfq_id=rfq_id,
                    quote_id=quote_id,
                    rule_id=int(rule["id"]),
                    outcome=str(rule["outcome"]),
                    details=f"Regla '{rule['name']}': {_format_reason(rule, enriched_quote)}",
                    source_reference=source_ref,
                    actor=actor,
                )

        db.execute_update(
            """
            UPDATE quotes
            SET price_usd = ?,
                status = ?,
                status_reason = ?,
                duplicate_of_quote_id = NULL,
                missing_fields = ?,
                evaluated_at = ?
            WHERE id = ?
            """,
            (price_usd, final_status, status_reason, missing_str, evaluated_at, quote_id),
        )
        db.log_event(
            event_type="STATUS_CHANGED",
            rfq_id=rfq_id,
            quote_id=quote_id,
            outcome=final_status,
            details=status_reason,
            source_reference=source_ref,
            actor=actor,
        )
        counts[final_status] += 1
        updated = db.fetch_one("SELECT * FROM quotes WHERE id = ?", (quote_id,))
        if updated:
            evaluated_quotes.append(updated)

    return {
        "rfq_id": rfq_id,
        "total_quotes": len(quotes),
        "summary": counts,
        "quotes": evaluated_quotes,
    }
