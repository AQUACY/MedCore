"""Connector for the standalone Hospital Management System.

MedCore AI tools map onto HMS's public REST API. HMS keeps its database, users,
and permission checks; every call goes out with that user's HMS token.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.services import hms_session
from app.services import runtime_config

NOT_CONNECTED = {
    "ok": False,
    "error": (
        "Your HMS account is not connected in this session. "
        "Sign out and sign in again so MedCore AI can reach HMS on your behalf. "
        "The HMS username and password must match this MedCore AI login."
    ),
}

_NO_URL = {
    "ok": False,
    "error": "HMS is not configured. Set the HMS URL on the Systems screen.",
}


def _base() -> str:
    return runtime_config.system_url("hms")


def _api() -> str:
    return f"{_base()}/api"


def _headers(user_id: int) -> dict[str, str] | None:
    token = hms_session.token(user_id)
    return {"Authorization": f"Bearer {token}"} if token else None


def _error(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except Exception:
        data = {}
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, list):
        detail = "; ".join(str(d.get("msg", d)) for d in detail)
    if isinstance(detail, dict):
        detail = detail.get("msg") or str(detail)
    return {"ok": False, "error": detail or f"HMS returned HTTP {resp.status_code}"}


def _rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("items", "users", "staff", "results", "data", "batches", "claims"):
            val = payload.get(key)
            if isinstance(val, list):
                return [r for r in val if isinstance(r, dict)]
    return []


async def health() -> str:
    base = _base()
    if not base:
        return "planned"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{base}/health")
            return "online" if r.status_code == 200 else "degraded"
    except Exception:
        return "offline"


async def _get(user_id: int, path: str, params: dict | None = None, *, auth: bool = True, timeout: float = 20.0) -> dict[str, Any]:
    if not _base():
        return _NO_URL
    headers: dict[str, str] | None
    if auth:
        headers = _headers(user_id)
        if not headers:
            return NOT_CONNECTED
    else:
        headers = None
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(f"{_api()}{path}", params=params, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


async def _send_json(user_id: int, method: str, path: str, body: dict, *, timeout: float = 30.0) -> dict[str, Any]:
    if not _base():
        return _NO_URL
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.request(method, f"{_api()}{path}", json=body, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        if not r.content:
            return {"ok": True, "result": {}}
        try:
            return {"ok": True, "result": r.json()}
        except Exception:
            return {"ok": True, "result": {}}


def _slim_staff(user: dict[str, Any]) -> dict[str, Any]:
    roles = [user.get("role")] if user.get("role") else []
    roles.extend(user.get("additional_roles") or [])
    return {
        "full_name": user.get("full_name"),
        "username": user.get("username"),
        "roles": [r for r in roles if r],
        "active": bool(user.get("is_active", True)),
    }


async def list_hms_staff(user_id: int, params: dict) -> dict[str, Any]:
    """People with HMS accounts — not Ticketing users, not patients."""
    out = await _get(user_id, "/staff/")
    if not out.get("ok"):
        err = str(out.get("error") or "")
        if "403" in err or "401" in err or "permission" in err.lower() or "not have" in err.lower():
            fallback = await _get(user_id, "/management/users")
            if fallback.get("ok"):
                rows = _rows(fallback.get("result"))
                people = [
                    {
                        "full_name": u.get("full_name"),
                        "username": u.get("username"),
                        "roles": [],
                        "active": True,
                    }
                    for u in rows
                ]
                return {
                    "ok": True,
                    "result": {
                        "kind": "people",
                        "source": "hms",
                        "user_count": len(people),
                        "active_count": len(people),
                        "users": people[:40],
                        "note": "HMS staff accounts (people). This is not the Ticketing roster.",
                    },
                }
            return {
                "ok": False,
                "error": (
                    "HMS did not allow listing staff. "
                    "That roster is visible to users HMS authorizes for staff management."
                ),
            }
        return out
    rows = _rows(out.get("result"))
    people = [_slim_staff(u) for u in rows]
    active = [p for p in people if p.get("active")]
    return {
        "ok": True,
        "result": {
            "kind": "people",
            "source": "hms",
            "user_count": len(people),
            "active_count": len(active),
            "users": people[:40],
            "note": "These are HMS staff accounts (people). This is not a Ticketing user count.",
        },
    }


async def list_hms_wards(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/wards", {"active_only": True})
    if not out.get("ok"):
        return out
    rows = _rows(out.get("result"))
    wards = [
        {
            "name": w.get("name"),
            "department_type": w.get("department_type"),
            "active": bool(w.get("is_active", True)),
        }
        for w in rows
    ]
    return {
        "ok": True,
        "result": {
            "kind": "wards",
            "source": "hms",
            "ward_count": len(wards),
            "wards": wards,
        },
    }


async def list_hms_doctors(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/consultation/doctors")
    if not out.get("ok"):
        return out
    rows = _rows(out.get("result"))
    doctors = [
        {
            "full_name": d.get("full_name"),
            "username": d.get("username"),
            "role": d.get("role"),
        }
        for d in rows
    ]
    return {
        "ok": True,
        "result": {
            "kind": "doctors",
            "source": "hms",
            "doctor_count": len(doctors),
            "doctors": doctors[:40],
        },
    }


def _slim_patient(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "surname": row.get("surname"),
        "other_names": row.get("other_names"),
        "gender": row.get("gender"),
        "age": row.get("age"),
        "card_number": row.get("card_number"),
        "insured": row.get("insured"),
    }


async def search_hms_patients(user_id: int, params: dict) -> dict[str, Any]:
    name = (params.get("name") or params.get("query") or "").strip()
    if not name:
        return {
            "ok": False,
            "error": "HMS patient search needs a name (or part of a name). There is no full patient census tool.",
        }
    out = await _get(user_id, "/patients/search/name", {"name": name})
    if not out.get("ok"):
        return out
    rows = _rows(out.get("result"))
    patients = [_slim_patient(p) for p in rows]
    return {
        "ok": True,
        "result": {
            "kind": "patients",
            "source": "hms",
            "query": name,
            "match_count": len(patients),
            "patients": patients[:20],
            "note": "Patients are not HMS staff/users.",
        },
    }


_MONTH_ALIASES = {
    "jan": "january",
    "january": "january",
    "feb": "february",
    "february": "february",
    "mar": "march",
    "march": "march",
    "apr": "april",
    "april": "april",
    "may": "may",
    "jun": "june",
    "june": "june",
    "jul": "july",
    "july": "july",
    "aug": "august",
    "august": "august",
    "sep": "september",
    "sept": "september",
    "september": "september",
    "oct": "october",
    "october": "october",
    "nov": "november",
    "november": "november",
    "dec": "december",
    "december": "december",
}


def _slim_import_batch(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row.get("id"),
        "file_name": row.get("file_name"),
        "uploaded_at": str(row.get("uploaded_at") or "")[:19],
        "claim_count": row.get("claim_count"),
        "finalized_count": row.get("finalized_count"),
        "pharmacy_vetted_count": row.get("pharmacy_vetted_count"),
        "doctor_vetted_count": row.get("doctor_vetted_count"),
        "assigned_count": row.get("assigned_count"),
        "flagged_count": row.get("flagged_count"),
    }


def _match_import_batch(row: dict[str, Any], *, month: str = "", file_name: str = "", year: str = "") -> bool:
    name = str(row.get("file_name") or "").lower()
    if file_name:
        needle = file_name.strip().lower()
        return needle in name or name in needle
    if month:
        token = _MONTH_ALIASES.get(month.strip().lower(), month.strip().lower())
        if token not in name:
            return False
        if year and str(year) not in name:
            return False
        return True
    if year:
        return str(year) in name
    return True


async def list_hms_imported_claim_batches(user_id: int, params: dict) -> dict[str, Any]:
    """GHIMS XML imports. Month lives in the file name (e.g. JUNE 2026.xml), not a mapped field."""
    out = await _get(user_id, "/claims/ghims-import/batches")
    if not out.get("ok"):
        return out
    rows = [_slim_import_batch(r) for r in _rows(out.get("result"))]
    month = str(params.get("month") or "").strip()
    file_name = str(params.get("file_name") or params.get("query") or "").strip()
    year = str(params.get("year") or "").strip()
    matched = [r for r in rows if _match_import_batch(r, month=month, file_name=file_name, year=year)]
    selected = matched if (month or file_name or year) else rows
    return {
        "ok": True,
        "result": {
            "kind": "imported_claim_batches",
            "claim_source": "imported",
            "filter_month": month or None,
            "filter_file_name": file_name or None,
            "filter_year": year or None,
            "batch_count": len(selected),
            "claim_count": sum(int(b.get("claim_count") or 0) for b in selected),
            "batches": selected,
            "note": (
                "Imported claims come from GHIMS XML uploads for vetting. "
                "They are not generated in HMS. The month is the XML file name "
                "(e.g. JUNE 2026.xml), not a calendar month field on each claim."
            ),
        },
    }


async def summarize_hms_main_claims(user_id: int, params: dict) -> dict[str, Any]:
    """Claims generated in HMS from encounters and prescriptions rendered in HMS."""
    out = await _get(user_id, "/claims/")
    if not out.get("ok"):
        return out
    rows = _rows(out.get("result"))
    by_status: dict[str, int] = {}
    for row in rows:
        code = str(row.get("status") or "unknown")
        by_status[code] = by_status.get(code, 0) + 1
    return {
        "ok": True,
        "result": {
            "kind": "main_claims",
            "claim_source": "main",
            "claim_count": len(rows),
            "by_status": by_status,
            "note": (
                "Main claims are generated in HMS: client services and prescriptions "
                "were rendered in HMS itself. These are not GHIMS XML imports."
            ),
        },
    }


async def get_hms_claims_dashboard(user_id: int, params: dict) -> dict[str, Any]:
    """Dashboard KPIs. source=main uses HMS-generated claims; imported XML has no mapped month."""
    source = str(params.get("source") or "main").strip().lower()
    if source in {"import", "imported", "ghims", "xml"}:
        # Import dashboard aggregates by calendar month and can time out.
        # XML batches are named by month and are the right imported source.
        month = str(params.get("month") or "").strip()
        batch_params: dict[str, Any] = {}
        if month and not (len(month) == 7 and month[4:5] == "-"):
            batch_params["month"] = month
        if params.get("file_name"):
            batch_params["file_name"] = params["file_name"]
        batches = await list_hms_imported_claim_batches(user_id, batch_params)
        if batches.get("ok"):
            result = batches["result"]
            result["requested"] = "imported_claims_dashboard"
            result["note"] = (
                "Imported claims are not month-mapped on the dashboard. "
                "These are GHIMS XML batches; the month is the file name "
                "(e.g. JUNE 2026.xml)."
            )
        return batches
    query: dict[str, Any] = {"source": "main"}
    if params.get("month"):
        query["month"] = params["month"]
    out = await _get(user_id, "/claims/dashboard", query)
    if not out.get("ok"):
        return out
    data = out.get("result") if isinstance(out.get("result"), dict) else {}
    kpis = data.get("kpis") if isinstance(data.get("kpis"), dict) else {}
    return {
        "ok": True,
        "result": {
            "kind": "claims_dashboard",
            "claim_source": "main",
            "month": data.get("month"),
            "kpis": {
                "total_volume": kpis.get("total_volume"),
                "total_cost": round(float(kpis.get("total_cost") or 0), 2),
                "avg_cost_per_claim": round(float(kpis.get("avg_cost_per_claim") or 0), 2),
            },
            "note": (
                "Main-claims dashboard for HMS-generated claims (encounters and "
                "prescriptions rendered in HMS). Not GHIMS XML imports."
            ),
        },
    }


def _lookup_val(*vals: Any) -> str | None:
    for val in vals:
        text = str(val).strip() if val is not None else ""
        if text:
            return text
    return None


def _slim_import_claim(row: dict[str, Any]) -> dict[str, Any]:
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    return {
        "item_id": row.get("id"),
        "claim_id": row.get("claim_claim_id") or payload.get("claimID"),
        "member_no": _lookup_val(row.get("member_no"), payload.get("memberNo")),
        "hin": _lookup_val(row.get("hin"), payload.get("hin")),
        "ghana_card": _lookup_val(
            row.get("ghana_card"),
            row.get("ghanaCard"),
            payload.get("ghanaCard"),
            payload.get("ghana_card"),
        ),
        "specialty": row.get("specialty_attended"),
        "status": row.get("status"),
        "visit_start_date": str(row.get("visit_start_date") or "")[:10],
        "type_of_service": row.get("type_of_service"),
        "pharmacy_vetted": bool(row.get("pharmacy_vetted")),
        "doctor_vetted": bool(row.get("doctor_vetted")),
        "flagged": bool(row.get("flag_comment")),
    }


def _claim_matches_filters(row: dict[str, Any], filters: dict[str, Any]) -> bool:
    specialty = str(filters.get("specialty") or "").strip().upper()
    if specialty:
        hay = str(row.get("specialty_attended") or "").upper()
        if specialty not in hay:
            return False
    status = str(filters.get("status") or "").strip().lower()
    if status and str(row.get("status") or "").strip().lower() != status:
        return False
    service = str(filters.get("type_of_service") or "").strip().lower()
    if service and service not in str(row.get("type_of_service") or "").lower():
        return False
    if "pharmacy_vetted" in filters and filters["pharmacy_vetted"] is not None:
        if bool(row.get("pharmacy_vetted")) != bool(filters["pharmacy_vetted"]):
            return False
    if "doctor_vetted" in filters and filters["doctor_vetted"] is not None:
        if bool(row.get("doctor_vetted")) != bool(filters["doctor_vetted"]):
            return False
    if filters.get("flagged") is True and not row.get("flag_comment"):
        return False
    claim_id = str(filters.get("claim_id") or "").strip().upper().replace(" ", "")
    if claim_id:
        got = str(row.get("claim_claim_id") or "").upper().replace(" ", "")
        if claim_id not in got and got not in claim_id:
            return False
    return True


def _filter_summary(file_name: str, filters: dict[str, Any], count: int) -> str:
    bits = [file_name or "imported batch"]
    if filters.get("specialty"):
        bits.append(str(filters["specialty"]).upper())
    if filters.get("status"):
        bits.append(str(filters["status"]))
    if filters.get("type_of_service"):
        bits.append(str(filters["type_of_service"]))
    if filters.get("pharmacy_vetted") is False:
        bits.append("not pharmacy-vetted")
    elif filters.get("pharmacy_vetted") is True:
        bits.append("pharmacy-vetted")
    if filters.get("doctor_vetted") is False:
        bits.append("not doctor-vetted")
    elif filters.get("doctor_vetted") is True:
        bits.append("doctor-vetted")
    if filters.get("flagged") is True:
        bits.append("flagged")
    return f"{' · '.join(bits)} ({count})"


async def filter_hms_imported_claims(user_id: int, params: dict) -> dict[str, Any]:
    """Filter claims inside one GHIMS XML batch. Does not dump the full list to the model."""
    batch_id = params.get("batch_id")
    file_name = str(params.get("file_name") or "").strip()
    month = str(params.get("month") or "").strip()
    year = str(params.get("year") or "").strip()
    if not batch_id:
        listed = await list_hms_imported_claim_batches(
            user_id,
            {"month": month, "file_name": file_name, "year": year},
        )
        if not listed.get("ok"):
            return listed
        batches = (listed.get("result") or {}).get("batches") or []
        if not batches:
            return {"ok": False, "error": "No matching GHIMS XML batch. Name the file (e.g. JUNE 2026.xml)."}
        if len(batches) > 1 and not (month or file_name or year):
            names = ", ".join(str(b.get("file_name") or b.get("id")) for b in batches[:8])
            return {"ok": False, "error": f"Several imported batches match. Pick one by file name: {names}."}
        batch_id = batches[0].get("id")
        file_name = str(batches[0].get("file_name") or file_name)
    out = await _get(user_id, f"/claims/ghims-import/batches/{batch_id}", timeout=90.0)
    if not out.get("ok"):
        return out
    data = out.get("result") if isinstance(out.get("result"), dict) else {}
    file_name = str(data.get("file_name") or file_name)
    filters = {
        "specialty": str(params.get("specialty") or "").strip() or None,
        "status": str(params.get("status") or "").strip() or None,
        "type_of_service": str(params.get("type_of_service") or "").strip() or None,
        "claim_id": str(params.get("claim_id") or "").strip() or None,
    }
    if "pharmacy_vetted" in params:
        filters["pharmacy_vetted"] = params.get("pharmacy_vetted")
    if "doctor_vetted" in params:
        filters["doctor_vetted"] = params.get("doctor_vetted")
    if "flagged" in params:
        filters["flagged"] = params.get("flagged")
    filters = {k: v for k, v in filters.items() if v is not None and v != ""}
    rows = [r for r in _rows(data) if _claim_matches_filters(r, filters)]
    slims = [_slim_import_claim(r) for r in rows]
    title = _filter_summary(file_name, filters, len(slims))
    result = {
        "kind": "imported_claims_filter",
        "claim_source": "imported",
        "batch_id": batch_id,
        "file_name": file_name,
        "filters": filters,
        "count": len(slims),
        "title": title,
        "filter_summary": title,
        "sample": [
            {
                "claim_id": s.get("claim_id"),
                "specialty": s.get("specialty"),
                "status": s.get("status"),
                "visit_start_date": s.get("visit_start_date"),
            }
            for s in slims[:5]
        ],
        "offer_workspace": True,
        "note": (
            "This is a count only. Open a working-set chat to list and edit these claims. "
            "The full list is not shown here."
        ),
    }
    return {"ok": True, "result": result, "workspace_claims": slims}


def _sanitize_payload(payload: Any) -> dict[str, Any]:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            return {}
    if not isinstance(payload, dict):
        return {}
    medicines = []
    for med in payload.get("medicines") or []:
        if not isinstance(med, dict):
            continue
        rx = med.get("prescription") if isinstance(med.get("prescription"), dict) else {}
        medicines.append(
            {
                "medicineCode": med.get("medicineCode"),
                "dispensedQty": med.get("dispensedQty"),
                "serviceDate": med.get("serviceDate"),
                "prescription": {
                    "dose": rx.get("dose"),
                    "frequency": rx.get("frequency"),
                    "duration": rx.get("duration"),
                },
            }
        )
    diagnoses = []
    for dx in payload.get("diagnoses") or []:
        if not isinstance(dx, dict):
            continue
        diagnoses.append(
            {
                "icd10": dx.get("icd10"),
                "gdrgCode": dx.get("gdrgCode"),
                "diagnosis": dx.get("diagnosis"),
            }
        )
    return {
        "claimID": payload.get("claimID"),
        "typeOfService": payload.get("typeOfService"),
        "typeOfAttendance": payload.get("typeOfAttendance"),
        "specialtyAttended": payload.get("specialtyAttended"),
        "dateOfService": payload.get("dateOfService"),
        "includesPharmacy": payload.get("includesPharmacy"),
        "serviceOutcome": payload.get("serviceOutcome"),
        "principalGDRG": payload.get("principalGDRG"),
        "medicines": medicines,
        "diagnoses": diagnoses,
        "investigations_count": len(payload.get("investigations") or []),
        "procedures_count": len(payload.get("procedures") or []),
    }


async def get_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    if not item_id:
        return {"ok": False, "error": "item_id is required."}
    out = await _get(user_id, f"/claims/ghims-import/items/{item_id}", timeout=30.0)
    if not out.get("ok"):
        return out
    item = out.get("result") if isinstance(out.get("result"), dict) else {}
    raw = item.get("payload")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    if not isinstance(raw, dict):
        raw = {}
    return {
        "ok": True,
        "result": {
            "kind": "imported_claim_item",
            "item_id": item.get("id"),
            "claim_id": item.get("claim_claim_id"),
            "status": item.get("status"),
            "row_index": item.get("row_index"),
            "batch_id": item.get("batch_id"),
            "pharmacy_vetted": bool(item.get("pharmacy_vetted")),
            "doctor_vetted": bool(item.get("doctor_vetted")),
            "flag_comment": item.get("flag_comment"),
            "claimit_errors": item.get("claimit_errors"),
            "payload": _sanitize_payload(raw),
        },
        "raw_payload": raw,
    }


async def update_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    payload = params.get("payload")
    if not item_id or not isinstance(payload, dict):
        return {"ok": False, "error": "item_id and payload are required."}
    return await _send_json(user_id, "PUT", f"/claims/ghims-import/items/{item_id}", {"payload": payload})


async def vet_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    by = str(params.get("by") or "").strip().lower()
    if not item_id or by not in {"pharmacy", "doctor"}:
        return {"ok": False, "error": "item_id and by=pharmacy|doctor are required."}
    body = {"by": by, "clear": bool(params.get("clear"))}
    return await _send_json(user_id, "PATCH", f"/claims/ghims-import/items/{item_id}/vet", body)


async def flag_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    if not item_id:
        return {"ok": False, "error": "item_id is required."}
    body: dict[str, Any] = {}
    if params.get("comment"):
        body["comment"] = params["comment"]
    return await _send_json(user_id, "PATCH", f"/claims/ghims-import/items/{item_id}/flag", body)


async def finalize_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    if not item_id:
        return {"ok": False, "error": "item_id is required."}
    return await _send_json(user_id, "PATCH", f"/claims/ghims-import/items/{item_id}/finalize", {})


async def reopen_hms_imported_claim_item(user_id: int, params: dict) -> dict[str, Any]:
    item_id = params.get("item_id")
    if not item_id:
        return {"ok": False, "error": "item_id is required."}
    return await _send_json(user_id, "PATCH", f"/claims/ghims-import/items/{item_id}/reopen", {})


async def get_hms_facility(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/facility-settings/public", auth=False)
    if not out.get("ok"):
        return out
    data = out.get("result") if isinstance(out.get("result"), dict) else {}
    return {
        "ok": True,
        "result": {
            "kind": "facility",
            "source": "hms",
            "display_name": data.get("display_name"),
            "facility_code": data.get("facility_code"),
        },
    }


_TOOLS = {
    "list_hms_staff": list_hms_staff,
    "list_hms_wards": list_hms_wards,
    "list_hms_doctors": list_hms_doctors,
    "search_hms_patients": search_hms_patients,
    "list_hms_imported_claim_batches": list_hms_imported_claim_batches,
    "filter_hms_imported_claims": filter_hms_imported_claims,
    "summarize_hms_main_claims": summarize_hms_main_claims,
    "get_hms_claims_dashboard": get_hms_claims_dashboard,
    "get_hms_facility": get_hms_facility,
    "get_hms_imported_claim_item": get_hms_imported_claim_item,
    "update_hms_imported_claim_item": update_hms_imported_claim_item,
    "vet_hms_imported_claim_item": vet_hms_imported_claim_item,
    "flag_hms_imported_claim_item": flag_hms_imported_claim_item,
    "finalize_hms_imported_claim_item": finalize_hms_imported_claim_item,
    "reopen_hms_imported_claim_item": reopen_hms_imported_claim_item,
}


async def call_tool(tool: str, params: dict, *, user_id: int) -> dict[str, Any]:
    handler = _TOOLS.get(tool)
    if not handler:
        return {"ok": False, "error": f"Unknown HMS tool: {tool}"}
    try:
        return await handler(user_id, params or {})
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"HMS is unreachable ({exc.__class__.__name__})."}
