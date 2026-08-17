"""Intent routing: users of Ticketing vs HMS are not mixed."""

from app.services.orchestrator import _forced_hms_tool, _forced_org_tool, classify_intent


def test_users_on_ticketing_app_is_org_not_tickets():
    assert classify_intent(
        "how many users are on the ticketing application?",
        last_domain=None,
    ) == "ticketing_org"
    assert classify_intent(
        "great, how many users are on the ticketing application?",
        last_domain="ticketing",
    ) == "ticketing_org"
    assert classify_intent("how many users?", last_domain="ticketing") == "ticketing_org"
    assert _forced_org_tool("ticketing_org", "how many users are on the ticketing application?") == (
        "list_app_users"
    )


def test_users_on_hms_is_not_ticketing():
    assert classify_intent("how many users were on the hms", last_domain=None) == "hms"
    assert classify_intent("how many users are on the HMS?", last_domain=None) == "hms"
    assert classify_intent("how many users?", last_domain=None, focus_system="hms") == "hms"
    assert classify_intent("how many users?", last_domain="hms") == "hms"
    assert classify_intent(
        "how many users are on the ticketing application?",
        last_domain=None,
        focus_system="hms",
    ) == "ticketing_org"
    assert _forced_hms_tool("hms", "how many users are on the hms") == "list_hms_staff"


def test_ticket_questions_stay_on_tickets():
    assert classify_intent("Show my open tickets", last_domain=None) == "ticketing"
    assert classify_intent("How many tickets do I have?", last_domain=None) == "ticketing"
    assert classify_intent("how many tickets?", last_domain="ticketing") == "ticketing"
    assert classify_intent("how many tickets do I have?", last_domain=None, focus_system="hms") == (
        "ticketing"
    )


def test_hms_claims_imported_vs_main():
    assert classify_intent("how many imported claims are in June?", last_domain=None) == "hms"
    assert classify_intent("show GHIMS XML batches", last_domain=None) == "hms"
    assert _forced_hms_tool("hms", "how many imported claims are in June?") == (
        "list_hms_imported_claim_batches"
    )
    assert _forced_hms_tool("hms", "summarize main claims") == "summarize_hms_main_claims"
    assert _forced_hms_tool("hms", "claims dashboard") == "get_hms_claims_dashboard"
    from app.services.orchestrator import _forced_hms_params

    assert _forced_hms_params("list_hms_imported_claim_batches", "imported claims in June") == {
        "month": "June"
    }
    assert _forced_hms_tool("hms", "filter OBGY from the batched june 2026") == (
        "filter_hms_imported_claims"
    )
    assert _forced_hms_params("filter_hms_imported_claims", "filter OBGY from june 2026") == {
        "month": "june",
        "year": "2026",
        "specialty": "OBGY",
    }
    assert classify_intent("filter OBGY from the batched june 2026", last_domain="hms") == "hms"
    assert classify_intent("tell me about the ticketing application", last_domain=None) == (
        "ticketing_org"
    )
    assert classify_intent("hello", last_domain=None) == "chat"


def test_claims_workspace_helpers():
    from app.services.claims_workspace import (
        apply_payload_edit,
        claim_id_in_text,
        extract_specialty,
        parse_date,
    )

    assert extract_specialty("filter obgy from june") == "OBGY"
    assert claim_id_in_text("open VE-0032-2606030121") == "VE-0032-2606030121"
    assert claim_id_in_text("member 0123456789") == "0123456789"
    from app.services.claims_workspace import find_in_workspace, identifiers_in_text

    ws = {
        "claims": [
            {
                "claim_id": "VE-0032-2606030121",
                "member_no": "0123456789",
                "hin": "HIN998877",
                "ghana_card": "GHA-111222333-4",
            }
        ]
    }
    assert find_in_workspace(ws, "VE-0032-2606030121")["claim_id"] == "VE-0032-2606030121"
    assert find_in_workspace(ws, "0123456789")["claim_id"] == "VE-0032-2606030121"
    assert find_in_workspace(ws, "HIN998877")["claim_id"] == "VE-0032-2606030121"
    assert find_in_workspace(ws, "GHA-111222333-4")["claim_id"] == "VE-0032-2606030121"
    assert "medicine" not in identifiers_in_text("change the date of medicine section 2")
    assert parse_date("12th August, 2026") == "2026-08-12"
    payload = {"medicines": [{"serviceDate": "2026-06-01"}, {"serviceDate": "2026-06-02"}]}
    updated, summary = apply_payload_edit(
        payload,
        "change the date of medicine section 2 of VE-0032-2606030121 to 12th August, 2026",
    )
    assert updated["medicines"][1]["serviceDate"] == "2026-08-12"
    assert "2026-08-12" in summary
