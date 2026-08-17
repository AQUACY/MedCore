from __future__ import annotations

import json
import re
import time
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.ai.models.ai import AIAuditLog, AIConversation, AIMessage
from app.modules.ai.providers.registry import get_provider
from app.modules.ai.services import prompts
from app.modules.ai.services.agent_tools import (
    TOOLS_SPEC,
    detect_tool_call,
    execute_tool,
    heuristic_tool_for_message,
)
from app.modules.ai.services.ollama_service import OllamaService
from app.modules.support.models.ticket import Category, Priority
from app.modules.support.schemas.ticket import PublicTicketCreate
from app.modules.support.services import public_ticket_service as public_svc
from app.shared.models.organization import Department
from app.shared.models.user import User


def _wants_ticket(message: str) -> bool:
    m = (message or "").lower()
    keys = (
        "create a ticket",
        "create ticket",
        "open a ticket",
        "report this",
        "report an issue",
        "file a ticket",
        "raise a ticket",
        "speak with it",
        "talk to it",
        "contact it",
        "need it help",
        "yes create",
        "please create",
        "make a ticket",
    )
    return any(k in m for k in keys)


def _needs_human_escalation(message: str) -> bool:
    m = (message or "").lower()
    keys = (
        "password",
        "wifi password",
        "wi-fi password",
        "connect automatically",
        "auto connect",
        "remote connect",
        "log me in",
        "give me the pin",
        "admin password",
        "vpn password",
    )
    return any(k in m for k in keys)


class AIService:
    """MedCore AI gateway — agent orchestration, tools, audit."""

    def __init__(self) -> None:
        self.ollama = OllamaService()
        self.settings = get_settings()

    async def health(self) -> dict[str, Any]:
        return await self.ollama.health()

    def _audit(
        self,
        db: Session,
        *,
        user: User | None,
        module: str,
        request_type: str,
        context_id: str | None,
        model_name: str | None,
        status: str,
        error_message: str | None,
        duration_ms: int | None,
    ) -> None:
        db.add(
            AIAuditLog(
                user_id=user.id if user else None,
                module=module,
                request_type=request_type,
                context_id=context_id,
                model_name=model_name,
                status=status,
                error_message=(error_message or "")[:1000] or None,
                duration_ms=duration_ms,
            )
        )
        db.commit()

    def _save_turn(
        self,
        db: Session,
        *,
        conversation_id: int | None,
        user: User | None,
        module: str,
        context_id: str | None,
        channel: str,
        user_message: str,
        assistant_message: str,
    ) -> int:
        if conversation_id:
            conv = db.query(AIConversation).filter(AIConversation.id == conversation_id).first()
            if not conv:
                conversation_id = None
        if not conversation_id:
            conv = AIConversation(
                user_id=user.id if user else None,
                module=module,
                context_id=context_id,
                title=(user_message or "")[:120],
                channel=channel,
            )
            db.add(conv)
            db.flush()
            conversation_id = conv.id
        db.add(AIMessage(conversation_id=conversation_id, role="user", content=user_message))
        db.add(AIMessage(conversation_id=conversation_id, role="assistant", content=assistant_message))
        db.commit()
        return conversation_id

    def _history(self, db: Session, conversation_id: int | None) -> list[dict[str, str]]:
        if not conversation_id:
            return []
        rows = (
            db.query(AIMessage)
            .filter(AIMessage.conversation_id == conversation_id)
            .order_by(AIMessage.id.asc())
            .all()
        )
        return [{"role": r.role, "content": r.content} for r in rows]

    async def _complete(
        self,
        db: Session,
        *,
        user: User | None,
        module: str,
        request_type: str,
        context_id: str | None,
        system: str,
        prompt: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        result = await self.ollama.generate(prompt, system=system)
        duration_ms = int((time.perf_counter() - started) * 1000)
        if not result.ok:
            self._audit(
                db,
                user=user,
                module=module,
                request_type=request_type,
                context_id=context_id,
                model_name=result.model,
                status="error",
                error_message=result.error,
                duration_ms=duration_ms,
            )
            return {
                "ok": False,
                "error": result.error
                or "MedCore AI is currently unavailable. Your ticketing system is still fully operational.",
                "model": result.model,
                "duration_ms": duration_ms,
                "disclaimer": "AI suggestions require human review.",
            }
        self._audit(
            db,
            user=user,
            module=module,
            request_type=request_type,
            context_id=context_id,
            model_name=result.model,
            status="ok",
            error_message=None,
            duration_ms=duration_ms,
        )
        return {
            "ok": True,
            "content": result.text,
            "model": result.model,
            "duration_ms": duration_ms,
            "disclaimer": "These are AI suggestions for human review — not official hospital policy or automated actions.",
        }

    async def pre_ticket_chat(
        self,
        db: Session,
        *,
        message: str,
        conversation_id: int | None = None,
        user: User | None = None,
    ) -> dict[str, Any]:
        history = self._history(db, conversation_id)
        prompt = prompts.pre_ticket_chat_prompt(message, history)
        out = await self._complete(
            db,
            user=user,
            module="ticketing",
            request_type="pre_ticket_chat",
            context_id=None,
            system=prompts.SYSTEM_ASSISTANT,
            prompt=prompt,
        )
        if out.get("ok"):
            cid = self._save_turn(
                db,
                conversation_id=conversation_id,
                user=user,
                module="ticketing",
                context_id=None,
                channel="public_pre_ticket",
                user_message=message,
                assistant_message=out["content"],
            )
            out["conversation_id"] = cid
            out["sources"] = []
            escalate = _needs_human_escalation(message) or _wants_ticket(message)
            out["suggest_create_ticket"] = True
            out["offer_create_ticket"] = escalate or "ticket" in (out.get("content") or "").lower()
        return out

    async def agent_chat(
        self,
        db: Session,
        *,
        user: User,
        message: str,
        conversation_id: int | None = None,
        channel: str = "agent",
    ) -> dict[str, Any]:
        history = self._history(db, conversation_id)
        tool_call = heuristic_tool_for_message(message)

        if not tool_call:
            decide = await self._complete(
                db,
                user=user,
                module="ticketing",
                request_type="agent_decide",
                context_id=None,
                system=prompts.SYSTEM_AGENT,
                prompt=prompts.agent_decide_prompt(message, history, TOOLS_SPEC),
            )
            if not decide.get("ok"):
                return decide
            tool_call = detect_tool_call(decide.get("content") or "")
            if not tool_call:
                # Model answered without a tool
                cid = self._save_turn(
                    db,
                    conversation_id=conversation_id,
                    user=user,
                    module="ticketing",
                    context_id=None,
                    channel=channel,
                    user_message=message,
                    assistant_message=decide["content"],
                )
                decide["conversation_id"] = cid
                decide["sources"] = [{"type": "agent", "id": "chat", "label": "MedCore AI agent"}]
                decide["suggest_create_ticket"] = False
                return decide

        tool_payload = execute_tool(db, user, tool_call)
        answer = await self._complete(
            db,
            user=user,
            module="ticketing",
            request_type="agent_tool_answer",
            context_id=tool_call.get("tool"),
            system=prompts.SYSTEM_AGENT,
            prompt=prompts.agent_answer_with_tools_prompt(message, tool_payload, history),
        )
        if answer.get("ok"):
            cid = self._save_turn(
                db,
                conversation_id=conversation_id,
                user=user,
                module="ticketing",
                context_id=None,
                channel=channel,
                user_message=message,
                assistant_message=answer["content"],
            )
            answer["conversation_id"] = cid
            answer["sources"] = [
                {
                    "type": "tool",
                    "id": str(tool_call.get("tool")),
                    "label": f"Live MedCore data · {tool_call.get('tool')}",
                }
            ]
            answer["tool_used"] = tool_call.get("tool")
            answer["tool_result"] = tool_payload.get("result")
        return answer

    async def ticket_action(
        self,
        db: Session,
        *,
        user: User,
        action: str,
        ticket_id: int,
        message: str | None = None,
        conversation_id: int | None = None,
    ) -> dict[str, Any]:
        provider = get_provider("ticketing")
        if not provider.can_access(db, user, ticket_id):
            self._audit(
                db,
                user=user,
                module="ticketing",
                request_type=action,
                context_id=str(ticket_id),
                model_name=None,
                status="denied",
                error_message="Forbidden",
                duration_ms=0,
            )
            return {"ok": False, "error": "You are not allowed to use AI on this ticket."}

        include_similar = action in {"suggest", "analyze", "chat"}
        try:
            ctx = provider.build(db, user, ticket_id, include_similar=include_similar)
        except PermissionError as exc:
            return {"ok": False, "error": str(exc)}

        if action == "analyze":
            prompt = prompts.analyze_ticket_prompt(ctx.text)
            request_type = "analyze"
        elif action == "summarize":
            prompt = prompts.summarize_ticket_prompt(ctx.text)
            request_type = "summarize"
        elif action == "suggest":
            prompt = prompts.suggest_resolution_prompt(ctx.text, ctx.metadata.get("similar_text") or "")
            request_type = "suggest"
        elif action == "generate_response":
            prompt = prompts.generate_response_prompt(ctx.text, message)
            request_type = "generate_response"
        elif action == "chat":
            history = self._history(db, conversation_id)
            prompt = prompts.ticket_chat_prompt(ctx.text, message or "", history)
            request_type = "chat"
        else:
            return {"ok": False, "error": f"Unknown action: {action}"}

        out = await self._complete(
            db,
            user=user,
            module="ticketing",
            request_type=request_type,
            context_id=str(ticket_id),
            system=prompts.SYSTEM_TICKET_ANALYST,
            prompt=prompt,
        )
        out["sources"] = ctx.sources
        if out.get("ok") and action == "chat" and message:
            cid = self._save_turn(
                db,
                conversation_id=conversation_id,
                user=user,
                module="ticketing",
                context_id=str(ticket_id),
                channel="support",
                user_message=message,
                assistant_message=out["content"],
            )
            out["conversation_id"] = cid
        return out

    async def draft_ticket_fields(
        self,
        db: Session,
        *,
        conversation_id: int | None,
        extras: str | None = None,
    ) -> dict[str, Any]:
        history = self._history(db, conversation_id)
        if not history and not extras:
            return {"ok": False, "error": "No conversation to draft a ticket from."}
        out = await self._complete(
            db,
            user=None,
            module="ticketing",
            request_type="draft_ticket",
            context_id=str(conversation_id) if conversation_id else None,
            system=prompts.SYSTEM_ASSISTANT,
            prompt=prompts.draft_ticket_from_chat_prompt(history, extras),
        )
        if not out.get("ok"):
            return out
        text = out.get("content") or ""
        m = re.search(r"\{.*\}", text, re.DOTALL)
        title = "Support request from MedCore AI chat"
        description = extras or "Staff requested help via MedCore AI."
        if history:
            transcript = "\n".join(f"{t['role']}: {t['content']}" for t in history[-10:])
            description = f"{description}\n\n--- Chat transcript ---\n{transcript}"
        if m:
            try:
                data = json.loads(m.group(0))
                title = (data.get("title") or title)[:255]
                if data.get("description"):
                    description = str(data["description"])
                    if history:
                        description += "\n\n--- Chat transcript ---\n" + "\n".join(
                            f"{t['role']}: {t['content']}" for t in history[-8:]
                        )
            except json.JSONDecodeError:
                pass
        return {"ok": True, "title": title, "description": description, "model": out.get("model")}

    async def create_ticket_from_chat(
        self,
        db: Session,
        *,
        conversation_id: int | None,
        requester_name: str,
        department_id: int,
        category_id: int | None = None,
        priority_id: int | None = None,
        location_id: int | None = None,
        contact_phone: str | None = None,
        contact_email: str | None = None,
        title: str | None = None,
        description: str | None = None,
        extras: str | None = None,
    ) -> dict[str, Any]:
        dept = db.query(Department).filter(Department.id == department_id).first()
        if not dept:
            return {"ok": False, "error": "Invalid department."}

        if not title or not description:
            drafted = await self.draft_ticket_fields(db, conversation_id=conversation_id, extras=extras)
            if drafted.get("ok"):
                title = title or drafted.get("title")
                description = description or drafted.get("description")
            else:
                history = self._history(db, conversation_id)
                title = title or "Support request from MedCore AI chat"
                description = description or (
                    extras
                    or "\n".join(f"{t['role']}: {t['content']}" for t in history[-12:])
                    or "Staff requested IT help via MedCore AI."
                )

        if not category_id:
            cat = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.id.asc()).first()
            if not cat:
                return {"ok": False, "error": "No ticket categories configured."}
            category_id = cat.id

        if not priority_id:
            pri = (
                db.query(Priority).filter(Priority.code == "medium").first()
                or db.query(Priority).order_by(Priority.id.asc()).first()
            )
            if not pri:
                return {"ok": False, "error": "No priorities configured."}
            priority_id = pri.id

        payload = PublicTicketCreate(
            title=(title or "Support request")[:255],
            description=description or "Created from MedCore AI chat.",
            category_id=category_id,
            subcategory_id=None,
            department_id=department_id,
            location_id=location_id,
            priority_id=priority_id,
            requester_name=requester_name.strip(),
            contact_phone=contact_phone,
            contact_email=contact_email,
        )
        ticket, pin = public_svc.create_public_ticket(db, payload)
        note = (
            f"I created a support ticket from this chat.\n\n"
            f"Ticket number: {ticket.ticket_number}\n"
            f"Tracking PIN: {pin}\n\n"
            f"Save these details. Use Track Ticket on MedCore to follow progress. "
            f"If you refresh this chat without an account, this conversation will disappear — "
            f"but your ticket remains in the system."
        )
        if conversation_id:
            self._save_turn(
                db,
                conversation_id=conversation_id,
                user=None,
                module="ticketing",
                context_id=str(ticket.id),
                channel="public_pre_ticket",
                user_message="[Create ticket from this chat]",
                assistant_message=note,
            )
        self._audit(
            db,
            user=None,
            module="ticketing",
            request_type="create_ticket_from_chat",
            context_id=str(ticket.id),
            model_name=None,
            status="ok",
            error_message=None,
            duration_ms=0,
        )
        return {
            "ok": True,
            "content": note,
            "conversation_id": conversation_id,
            "ticket_number": ticket.ticket_number,
            "access_pin": pin,
            "ticket_id": ticket.id,
            "suggest_create_ticket": False,
            "disclaimer": "Ticket created. Keep your number and PIN safe.",
            "sources": [{"type": "ticket", "id": str(ticket.id), "label": ticket.ticket_number}],
        }

    async def chat(
        self,
        db: Session,
        *,
        user: User | None,
        message: str,
        module: str = "ticketing",
        context_id: int | str | None = None,
        conversation_id: int | None = None,
        channel: str = "support",
    ) -> dict[str, Any]:
        if channel == "public_pre_ticket":
            return await self.pre_ticket_chat(
                db, message=message, conversation_id=conversation_id, user=user
            )
        if channel == "agent" or (module == "ticketing" and not context_id and user is not None):
            if user is None:
                return {"ok": False, "error": "Authentication required for MedCore AI agent."}
            return await self.agent_chat(
                db, user=user, message=message, conversation_id=conversation_id, channel="agent"
            )
        if module == "knowledge":
            return {
                "ok": False,
                "error": "Hospital Knowledge AI will be introduced later. Ticketing AI is available now.",
            }
        if user is None:
            return {"ok": False, "error": "Authentication required for this AI module."}
        if module != "ticketing":
            return {"ok": False, "error": f"AI module '{module}' is not available yet."}
        if not context_id:
            return await self.agent_chat(
                db, user=user, message=message, conversation_id=conversation_id, channel="agent"
            )
        return await self.ticket_action(
            db,
            user=user,
            action="chat",
            ticket_id=int(context_id),
            message=message,
            conversation_id=conversation_id,
        )
