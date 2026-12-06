
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.agent import ApprovalPreview
from core.agent_service import AgentService

logger = logging.getLogger("burmalda.api")


class ChatRequest(BaseModel):
    conversation_id: str = Field(
        default="personal",
        min_length=1,
        max_length=100,
    )
    message: str = Field(
        min_length=1,
        max_length=20000,
    )


class ChatResponse(BaseModel):
    conversation_id: str
    response: str
    approvals: tuple[ApprovalPreview, ...]


def create_app(
    agent_service: AgentService,
) -> FastAPI:
    app = FastAPI(
        title="Burmalda API",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.agent_service = agent_service

    @app.get("/api/health")
    async def health():
        return {
            "status": "ok",
            "application": "Burmalda",
        }

    @app.post(
        "/api/chat",
        response_model=ChatResponse,
    )
    async def chat(request: ChatRequest):
        try:
            response = await agent_service.send_message(
                request.conversation_id,
                request.message,
            )

            return ChatResponse(
                conversation_id=request.conversation_id,
                response=response.text,
                approvals=response.approvals,
            )

        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail=str(error),
            )

        except Exception:
            logger.exception("Ошибка API чата")
            raise HTTPException(
                status_code=500,
                detail="Не удалось обработать сообщение",
            )

    @app.post("/api/conversations/{conversation_id}/reset")
    async def reset_conversation(conversation_id: str):
        await agent_service.reset_conversation(conversation_id)

        return {
            "success": True,
            "conversation_id": conversation_id,
        }

    return app
