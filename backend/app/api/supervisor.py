from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.supervisor import SupervisorChatRequest, SupervisorChatResponse
from app.services.supervisor import supervisor_chat

router = APIRouter(prefix="/supervisor", tags=["Supervisor"])


@router.post("/chat", response_model=SupervisorChatResponse)
def chat(request: SupervisorChatRequest, db: Session = Depends(get_db)):
    return supervisor_chat(db, request)
