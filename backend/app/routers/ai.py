from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.ai import assistant, recommendations
from app.db import get_cursor
from app.repositories import conversations as conversations_repo
from app.schemas.ai import ConversationDetail, ConversationOut, MessageCreate, MessageOut, TipOut, TipRefresh
from app.security.deps import current_user
from app.security.rate_limit import enforce
from app.security.sessions import CurrentUser

router = APIRouter(tags=["ai"])

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get("/recommendations", response_model=TipOut)
def get_tip(setup_id: Annotated[int | None, Query(ge=1)] = None, user: CurrentUser = Depends(current_user)):
    return recommendations.get_tip(user.id, user.timezone, setup_id)


@router.post("/recommendations/refresh", response_model=TipOut)
def refresh_tip(body: TipRefresh, user: CurrentUser = Depends(current_user)):
    enforce("tip_refresh_user", str(user.id))
    return recommendations.get_tip(user.id, user.timezone, body.setup_id, force_refresh=True)


@router.get("/assistant/conversations", response_model=list[ConversationOut])
def list_conversations(user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return conversations_repo.list_for_user(cur, user.id)


@router.post("/assistant/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        return conversations_repo.create(cur, user.id)


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        conversation = conversations_repo.get(cur, user.id, conversation_id)
        messages = conversations_repo.messages(cur, user.id, conversation_id)
    return {**conversation, "messages": messages}


@router.post("/assistant/conversations/{conversation_id}/messages", response_model=list[MessageOut],
             status_code=status.HTTP_201_CREATED)
def send_message(body: MessageCreate, conversation_id: Id, user: CurrentUser = Depends(current_user)):
    """Returns the saved question and the assistant's reply."""
    enforce("assistant_user", str(user.id))
    return assistant.ask(user.id, user.timezone, conversation_id, body.content)


@router.delete("/assistant/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        conversations_repo.delete(cur, user.id, conversation_id)
