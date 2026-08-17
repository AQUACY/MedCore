from sqlalchemy.orm import Session

from app.shared.models import AuditLog, Notification, User


def write_audit(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    ticket_id: int | None = None,
    details: str | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ticket_id=ticket_id,
        details=details,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def notify_user(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    event_type: str,
    ticket_id: int | None = None,
    channel: str = "in_app",
) -> Notification:
    n = Notification(
        user_id=user_id,
        title=title,
        message=message,
        event_type=event_type,
        ticket_id=ticket_id,
        channel=channel,
    )
    db.add(n)
    return n


def notify_users_by_role(
    db: Session,
    *,
    role_code: str,
    title: str,
    message: str,
    event_type: str,
    ticket_id: int | None = None,
) -> list[Notification]:
    users = db.query(User).filter(User.is_active.is_(True)).all()
    created: list[Notification] = []
    for user in users:
        if any(r.code == role_code for r in user.roles):
            created.append(
                notify_user(
                    db,
                    user_id=user.id,
                    title=title,
                    message=message,
                    event_type=event_type,
                    ticket_id=ticket_id,
                )
            )
    return created


class NotificationChannel:
    """Pluggable notification channel interface for future email/SMS providers."""

    name = "base"

    def send(self, notification: Notification) -> None:
        raise NotImplementedError


class InAppChannel(NotificationChannel):
    name = "in_app"

    def send(self, notification: Notification) -> None:
        # Persistence is handled by notify_user; no external delivery.
        return None


class EmailChannelStub(NotificationChannel):
    name = "email"

    def send(self, notification: Notification) -> None:
        # Stub for future SMTP integration.
        return None


class SmsChannelStub(NotificationChannel):
    name = "sms"

    def send(self, notification: Notification) -> None:
        # Stub for future SMS provider integration.
        return None
