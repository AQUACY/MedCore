from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/connector", tags=["connector"])

MANIFEST = {
    "system_id": "knowledge",
    "name": "MedCore Knowledge",
    "status": "online",
    "capabilities": [
        {"name": "search_knowledge", "kind": "read", "required_permissions": ["document.view"]},
        {"name": "ask_knowledge", "kind": "read", "required_permissions": ["ai.ask"]},
        {"name": "get_document", "kind": "read", "required_permissions": ["document.view"]},
        {"name": "get_my_knowledge_work", "kind": "read", "required_permissions": ["document.view"]},
        {"name": "list_knowledge_events", "kind": "read", "required_permissions": ["document.view"]},
        {"name": "create_knowledge_document", "kind": "write", "required_permissions": ["document.create"]},
        {"name": "submit_knowledge_document", "kind": "write", "required_permissions": ["document.submit"]},
        {"name": "approve_knowledge_item", "kind": "write", "required_permissions": ["document.approve"]},
        {"name": "create_knowledge_event", "kind": "write", "required_permissions": ["document.view"]},
    ],
}


@router.get("/manifest")
def manifest():
    settings = get_settings()
    data = dict(MANIFEST)
    data["base_url"] = f"http://127.0.0.1:8011"
    data["app"] = settings.app_name
    return data
