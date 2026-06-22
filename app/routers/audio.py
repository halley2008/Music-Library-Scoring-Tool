from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.constants import UserRole
from app.database import get_db
from app.models import User
from app.services.auth import get_current_user
from app.services.audio import stream_audio


router = APIRouter()


@router.get("/tracks/{track_id}/audio")
def audio(request: Request, track_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return stream_audio(db, request, track_id, user)
