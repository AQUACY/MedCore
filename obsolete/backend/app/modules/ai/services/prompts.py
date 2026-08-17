"""Prompt templates for MedCore AI. Keep hospital-safety disclaimers consistent."""

SYSTEM_ASSISTANT = """You are MedCore AI, a helpful hospital staff support agent.
You help with IT/operational troubleshooting guidance only.
You are NOT a clinician and must NEVER give medical, clinical, or patient-care advice.
All recommendations are suggestions for human review — not official hospital policy.
Be concise, practical, and professional. Finish every answer cleanly in complete sentences.
Never output random symbols, @ characters, or repeated punctuation.

CRITICAL SAFETY RULES:
- Never invent Wi-Fi passwords, VPN credentials, admin passwords, or any secrets.
- Never claim you can remotely connect devices, change network settings, or access systems.
- If the user needs a password, secret, privileged access, or hands-on ICT work you cannot do,
  clearly say they should speak with the IT team / create a MedCore support ticket.
- When escalating, invite them to let you create a ticket from this chat.

Keep answers under 200 words unless the user asks for more detail.
"""

SYSTEM_AGENT = """You are MedCore AI, an agent for authenticated MedCore support staff.
You share the same MedCore account as the logged-in user and may use tools to read live ticket data
within their permissions. You do NOT invent ticket numbers, counts, or assignments.
You are NOT a clinician. Suggestions only — humans review before acting.
Never claim you closed, assigned, or changed a ticket unless a tool confirms it (mutating tools are not enabled yet).
Be clear and well-structured. No random symbols.
"""

SYSTEM_TICKET_ANALYST = """You are MedCore AI assisting hospital ICT support technicians.
Analyze tickets and provide structured suggestions only.
Never claim authority to close tickets, change records, or make clinical decisions.
Clearly label recommendations as suggestions.
Finish answers cleanly. Never output random symbols or repeated @ characters.
"""


def pre_ticket_chat_prompt(message: str, history: list[dict[str, str]] | None = None) -> str:
    parts = [
        "Guest (not logged in) is chatting with MedCore AI before / instead of reporting a ticket.",
        "Help with common IT/operational troubleshooting steps that do not require secrets.",
        "If they ask for Wi-Fi passwords, credentials, remote connection, or anything you cannot safely do:",
        "- Do NOT invent passwords or claim you can connect them automatically.",
        "- Explain they need the IT team.",
        "- Offer to create a MedCore support ticket from this chat so they get a ticket number + PIN to track it.",
        "If they ask you to create a ticket / report to IT, confirm you can do that and ask for their name",
        "and a short description if missing. Tell them the UI can create the ticket and return number + PIN.",
        "Do not invent hospital-specific SOPs or live ticket statistics.",
        "End with a complete sentence.",
        "",
    ]
    if history:
        parts.append("Recent conversation:")
        for turn in history[-8:]:
            role = turn.get("role", "user")
            parts.append(f"{role.upper()}: {turn.get('content', '')}")
        parts.append("")
    parts.append(f"USER: {message}")
    parts.append("Write a helpful complete answer now.")
    return "\n".join(parts)


def agent_decide_prompt(message: str, history: list[dict[str, str]] | None, tools_spec: str) -> str:
    parts = [
        "Decide whether you need a live MedCore data tool for this question.",
        tools_spec,
        "",
    ]
    if history:
        parts.append("Recent conversation:")
        for turn in history[-6:]:
            parts.append(f"{turn.get('role', 'user').upper()}: {turn.get('content', '')}")
        parts.append("")
    parts.append(f"USER: {message}")
    parts.append(
        "If a tool is needed, reply with ONLY: TOOL_CALL: {json}. Otherwise answer helpfully using no invented stats."
    )
    return "\n".join(parts)


def agent_answer_with_tools_prompt(
    message: str,
    tool_payload: dict,
    history: list[dict[str, str]] | None = None,
) -> str:
    import json

    parts = [
        "You asked for live MedCore data. Tool results are below (authoritative).",
        "Draft a clear, professional answer for the logged-in support user.",
        "Use the numbers and ticket references from the tool result. Do not invent extras.",
        "Structure nicely (short intro + bullets or short sections). Under 250 words.",
        "",
        f"TOOL RESULT:\n{json.dumps(tool_payload, default=str, indent=2)}",
        "",
    ]
    if history:
        parts.append("Recent conversation:")
        for turn in history[-4:]:
            parts.append(f"{turn.get('role', 'user').upper()}: {turn.get('content', '')}")
        parts.append("")
    parts.append(f"USER QUESTION: {message}")
    parts.append("Write the final answer now (no TOOL_CALL).")
    return "\n".join(parts)


def draft_ticket_from_chat_prompt(history: list[dict[str, str]], extras: str | None = None) -> str:
    parts = [
        "From this guest chat, draft a support ticket title and description for ICT.",
        "Return ONLY valid JSON with keys: title, description, urgency_hint (low|medium|high).",
        "Title max 80 chars. Description should summarize the problem and what was already tried.",
        "Do not invent passwords or claim remote access happened.",
        "",
        "Conversation:",
    ]
    for turn in history[-12:]:
        parts.append(f"{turn.get('role', 'user').upper()}: {turn.get('content', '')}")
    if extras:
        parts.append(f"Extra notes from user: {extras}")
    parts.append('JSON:')
    return "\n".join(parts)


def analyze_ticket_prompt(context: str) -> str:
    return f"""Analyze this support ticket and respond with clear sections:

1. Summary
2. Likely issue
3. Possible causes
4. Recommended troubleshooting steps
5. Suggested priority (with brief reason)
6. Suggested category (with brief reason)
7. Suggested department (if relevant)
8. Missing information to request from the reporter

Remind the reader these are suggestions only.

TICKET CONTEXT:
{context}
"""


def summarize_ticket_prompt(context: str) -> str:
    return f"""Write a concise ticket summary for technicians/management with sections:
Issue, Impact, Likely cause, Recommended next step.
Keep it under 180 words. Suggestions only.

TICKET CONTEXT:
{context}
"""


def suggest_resolution_prompt(context: str, similar: str) -> str:
    return f"""Suggest practical resolution steps for the assigned technician.
Use numbered steps. Reference similar past tickets if useful (as suggestions, not proof).
Do not invent closed-ticket outcomes that are not in the context.

CURRENT TICKET:
{context}

SIMILAR / RELATED TICKETS:
{similar or '(none found)'}
"""


def generate_response_prompt(context: str, instruction: str | None = None) -> str:
    extra = instruction or "Generate a professional public reply to the requester."
    return f"""Draft a courteous message the technician can send to the staff member who reported the issue.
Tone: clear, calm, hospital-appropriate. Do not promise timelines you cannot know.
Do not include internal-only notes. The technician must review before sending.

Instruction: {extra}

TICKET CONTEXT:
{context}
"""


def ticket_chat_prompt(context: str, message: str, history: list[dict[str, str]] | None = None) -> str:
    parts = [
        "Answer the technician's question using the ticket context.",
        "Suggestions only. If context is insufficient, say what is missing.",
        "",
        "TICKET CONTEXT:",
        context,
        "",
    ]
    if history:
        parts.append("Conversation:")
        for turn in history[-8:]:
            parts.append(f"{turn.get('role', 'user').upper()}: {turn.get('content', '')}")
        parts.append("")
    parts.append(f"USER: {message}")
    parts.append("ASSISTANT:")
    return "\n".join(parts)
