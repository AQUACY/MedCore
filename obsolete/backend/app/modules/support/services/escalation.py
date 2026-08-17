from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session, joinedload

from app.core.database import SessionLocal
from app.modules.support.models.ticket import EscalationEvent, EscalationRule, Ticket, TicketStatus
from app.modules.support.services.ticket_service import mark_overdue_tickets
from app.shared.models import User
from app.shared.services.audit import notify_user, write_audit


def run_escalation_check() -> dict:
    db = SessionLocal()
    try:
        overdue_count = mark_overdue_tickets(db)
        escalated = 0
        rules = db.query(EscalationRule).filter(EscalationRule.is_active.is_(True)).all()
        now = datetime.now(UTC)
        open_statuses = (
            db.query(TicketStatus)
            .filter(TicketStatus.code.in_(["new", "acknowledged", "assigned", "in_progress", "pending", "reopened"]))
            .all()
        )
        open_ids = {s.id for s in open_statuses}
        tickets = (
            db.query(Ticket)
            .options(joinedload(Ticket.status), joinedload(Ticket.priority))
            .filter(Ticket.status_id.in_(open_ids))
            .all()
        )

        for rule in rules:
            for ticket in tickets:
                if rule.priority_id and ticket.priority_id != rule.priority_id:
                    continue
                if ticket.escalated and rule.trigger_type != "sla_breach":
                    continue
                age_minutes = (now - ticket.created_at.replace(tzinfo=UTC)).total_seconds() / 60 if ticket.created_at else 0
                triggered = False
                message = ""

                if rule.trigger_type == "no_ack":
                    if not ticket.acknowledged_at and age_minutes >= rule.threshold_minutes:
                        triggered = True
                        message = f"No acknowledgement within {rule.threshold_minutes} minutes"
                elif rule.trigger_type == "no_progress":
                    if ticket.status and ticket.status.code in {"new", "acknowledged", "assigned"}:
                        if age_minutes >= rule.threshold_minutes:
                            triggered = True
                            message = f"No progress within {rule.threshold_minutes} minutes"
                elif rule.trigger_type == "sla_breach":
                    if ticket.is_overdue or (ticket.sla_due_at and ticket.sla_due_at.replace(tzinfo=UTC) < now):
                        triggered = True
                        message = "SLA breached"

                if not triggered:
                    continue

                already = (
                    db.query(EscalationEvent)
                    .filter(
                        EscalationEvent.ticket_id == ticket.id,
                        EscalationEvent.trigger_type == rule.trigger_type,
                    )
                    .first()
                )
                if already:
                    continue

                supervisors = (
                    db.query(User)
                    .options(joinedload(User.roles))
                    .filter(User.is_active.is_(True))
                    .all()
                )
                notified_id = None
                for u in supervisors:
                    if any(r.code == rule.escalate_to_role for r in u.roles):
                        notify_user(
                            db,
                            user_id=u.id,
                            title="Ticket escalated",
                            message=f"{ticket.ticket_number}: {message}",
                            event_type="ticket.escalated",
                            ticket_id=ticket.id,
                        )
                        notified_id = u.id
                ticket.escalated = True
                db.add(
                    EscalationEvent(
                        ticket_id=ticket.id,
                        rule_id=rule.id,
                        trigger_type=rule.trigger_type,
                        message=message,
                        notified_user_id=notified_id,
                    )
                )
                write_audit(
                    db,
                    user_id=None,
                    action="ticket.escalated",
                    entity_type="ticket",
                    entity_id=str(ticket.id),
                    ticket_id=ticket.id,
                    details=message,
                )
                escalated += 1

        db.commit()
        return {"overdue_marked": overdue_count, "escalated": escalated}
    finally:
        db.close()


if __name__ == "__main__":
    print(run_escalation_check())
