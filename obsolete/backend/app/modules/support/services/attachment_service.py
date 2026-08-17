import os
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.support.models.ticket import Ticket, TicketAttachment
from app.shared.models import User


async def save_attachment(db: Session, user: User, ticket: Ticket, file: UploadFile) -> TicketAttachment:
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in settings.allowed_extensions_list:
        raise HTTPException(status_code=400, detail=f"File type not allowed: {ext}")

    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail="File too large")

    upload_root = Path(settings.upload_dir) / "tickets" / str(ticket.id)
    upload_root.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    storage_path = upload_root / stored_name
    with open(storage_path, "wb") as f:
        f.write(content)

    att = TicketAttachment(
        ticket_id=ticket.id,
        uploaded_by_id=user.id,
        filename=file.filename,
        stored_name=stored_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        storage_path=str(storage_path),
    )
    db.add(att)
    db.flush()
    return att
