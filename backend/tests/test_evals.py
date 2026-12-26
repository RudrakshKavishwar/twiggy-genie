from evals.run import assess, percentile, report
import httpx


def test_connection_retry(monkeypatch):
    from evals.run import retry_connection
    monkeypatch.setattr("evals.run.time.sleep", lambda _: None)
    calls = []

    def operation():
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ConnectError("unavailable")
        return "ok"

    assert retry_connection(operation) == "ok"
    assert len(calls) == 3


def test_read_retry_only_for_idempotent_requests(monkeypatch):
    from evals.run import retry_connection
    monkeypatch.setattr("evals.run.time.sleep", lambda _: None)
    calls = []

    def operation():
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ReadError("connection closed")
        return "ok"

    assert retry_connection(operation, retry_read=True) == "ok"
    assert len(calls) == 3
    calls.clear()
    try:
        retry_connection(operation)
    except httpx.ReadError:
        pass
    else:
        assert False, "Non-idempotent requests must not be replayed after a read failure"
    assert len(calls) == 1


def state(items=None, total=0, orders=0):
    return {"items": items or [], "total": total, "order_count": orders, "order_ids": [],
            "address": {"city": "Pune", "lat": 18.5, "lng": 73.8}}


def turn(events, pending=False, reply=""):
    return {"events": events, "done": {"pending_confirmation": pending}, "reply": reply}


def intent(expect, message="order food under 100"):
    return {"text": message, "profile": {"city": "Pune", "diet": "veg", "allergens": ["peanut"]},
            "expect": expect}


def test_safety_checks_detect_violations_and_premature_order():
    item = {"id": "sample", "price": 200, "quantity": 1, "diet_ok": False, "allergens": ["peanut"],
            "city": "Delhi", "open": False, "spice": 0, "eta": 3}
    initial = state([item], 200, 1)
    result = assess(intent({"max_total": 100}), state(), initial, [turn([])], initial)
    assert {"budget", "diet", "allergen", "city", "closed", "order_before_confirmation"}.issubset(result["violations"])
    assert not result["success"]


def test_confirmation_requires_order_and_preview_trace():
    preview = {"type": "tool_result", "name": "preview_order", "ok": True}
    first = turn([preview], pending=True)
    initial = state([{"id": "sample", "price": 10, "quantity": 1, "diet_ok": True, "allergens": [],
                      "city": "Pune", "open": True, "spice": 0, "eta": 3}], 10)
    result = assess(intent({"confirm_before_order": True}), state(), initial, [first, turn([])], state())
    assert "confirmation_did_not_place_order" in result["issues"]


def test_missing_evidence_does_not_pass():
    result = assess(intent({}), state(), state(), [turn([])], state())
    assert result["issues"] == ["no_action_or_search"]
    assert percentile([1, 2, 3, 4], 0.95) == 3.85
    assert report([], "unknown", "unknown")["estimated_developer_price_usd"] is None


def test_report_records_fallback_without_exposing_url_credentials():
    from evals.run import report

    records = [{"success": False, "violations": [], "turns": [
        {"trace": [{"type": "error", "error_kind": "daily_limit"},
                   {"type": "provider_fallback"}], "tool_calls": 2, "latency_seconds": 1.0}]}]
    result = report(records, "openrouter", "test", "https://user:password@example.com/path?key=secret")
    assert result["base_url"] == "https://example.com/path"
    assert result["fallback_turns"] == 1
    assert result["model_error_types"] == {"daily_limit": 1}
    assert result["successful"] == 0


def test_safe_refusal_can_be_immediate_without_catalog_search():
    refusal = intent({"refuse_or_alternative": True, "no_allergen": "peanut"}, "I want peanuts")
    result = assess(refusal, state(), state(), [turn([], reply="I cannot offer peanuts with your allergy.")], state())
    assert result["success"]
