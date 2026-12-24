import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.ratelimit import limiter
from app.models import AIMessage, AISession
from app.schemas import ChatIn, FeedbackIn, PropertyCard
from app.services import entitlements
from app.services import properties as props
from app.services.ai.assistant import AIUnavailable, history_from_messages, run_assistant

router = APIRouter(prefix="/ai", tags=["ai"])
_s = get_settings()

SUGGESTED_PROMPTS = [
    "Find properties under AED 1 million",
    "Which Dubai areas have attractive rental yields?",
    "Compare Dubai Marina and Business Bay",
    "Calculate my investment returns",
    "Find off-plan investment opportunities",
    "Explain the risks of off-plan projects",
]


@router.get("/suggestions")
def suggestions() -> list[str]:
    return SUGGESTED_PROMPTS


def _message_out(db, m: AIMessage) -> dict:
    cards = []
    for pid in m.property_ids or []:
        try:
            p = props.get_active(db, uuid.UUID(pid))
        except ValueError:
            continue
        if p:
            cards.append(PropertyCard.model_validate(props.card(p)).model_dump(mode="json"))
    return {"id": str(m.id), "role": m.role, "content": m.content, "sources": m.sources, "properties": cards,
            "status": m.status, "feedback": m.feedback, "created_at": m.created_at}


@router.post("/chat")
@limiter.limit(_s.rate_limit_ai)
def chat(request: Request, body: ChatIn, user: CurrentUser, db: DB) -> dict:
    if body.session_id:
        session = db.get(AISession, body.session_id)
        if session is None or session.user_id != user.id:
            raise HTTPException(404, "Conversation not found")
    else:
        session = AISession(user_id=user.id, title=body.message[:80])
        db.add(session)
        db.flush()

    remaining = entitlements.consume_daily(db, user, "ai_questions", "ai_questions_per_day")
    history = history_from_messages(session.messages)
    context = None
    if body.property_ids:
        context = "the user has selected property ids " + ", ".join(str(i) for i in body.property_ids)

    user_msg = AIMessage(session_id=session.id, role="user", content=body.message)
    db.add(user_msg)
    db.commit()  # persist question and usage before the (slow) model call

    try:
        reply = run_assistant(db, history, body.message, context)
    except AIUnavailable as e:
        db.add(AIMessage(session_id=session.id, role="assistant", content=str(e), status="error"))
        entitlements.refund_daily(db, user, "ai_questions")  # a failed answer must not use up the quota
        db.commit()
        raise HTTPException(503, {"code": "ai_unavailable", "message": str(e)}) from None

    msg = AIMessage(
        session_id=session.id, role="assistant", content=reply.text, sources=reply.sources,
        property_ids=reply.property_ids, tool_calls=reply.tool_calls, input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens, latency_ms=reply.latency_ms, status=reply.status,
    )
    db.add(msg)
    db.commit()
    return {"session_id": str(session.id), "message": _message_out(db, msg), "remaining_today": remaining}


@router.get("/sessions")
def list_sessions(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(AISession).where(AISession.user_id == user.id).order_by(AISession.updated_at.desc()).limit(50)).all()
    return [{"id": str(s.id), "title": s.title, "updated_at": s.updated_at} for s in rows]


def _own_session(db, user, sid: uuid.UUID) -> AISession:
    s = db.get(AISession, sid)
    if s is None or s.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return s


@router.get("/sessions/{sid}")
def get_session(sid: uuid.UUID, user: CurrentUser, db: DB) -> dict:
    s = _own_session(db, user, sid)
    return {"id": str(s.id), "title": s.title, "messages": [_message_out(db, m) for m in s.messages]}


@router.delete("/sessions/{sid}", status_code=204)
def delete_session(sid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    db.delete(_own_session(db, user, sid))
    db.commit()


@router.post("/messages/{mid}/feedback", status_code=204)
def feedback(mid: uuid.UUID, body: FeedbackIn, user: CurrentUser, db: DB) -> None:
    m = db.get(AIMessage, mid)
    if m is None or m.session.user_id != user.id or m.role != "assistant":
        raise HTTPException(404, "Message not found")
    m.feedback = body.rating
    db.commit()
