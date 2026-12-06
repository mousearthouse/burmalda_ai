
import logging
import os
from contextlib import ExitStack
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.agent import ApprovalPreview
from core.agent_service import AgentService
from core.state import SharedState
from main import build_agent
from tools.reminders import ReminderScheduler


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


def create_app() -> FastAPI:
    # Одно хранилище для всех веб-диалогов.
    state_store = SharedState()

    # MCP-соединения должны оставаться открытыми,
    # пока работает соответствующий Agent.
    mcp_stacks: dict[str, ExitStack] = {}

    mcp_config_value = os.getenv("BURMALDA_MCP_CONFIG")
    mcp_config = (
        Path(mcp_config_value)
        if mcp_config_value
        else None
    )

    def agent_factory(
        conversation_id: str,
        interface_source: str,
    ):
        agent, stack = build_agent(
            mcp_config=mcp_config,
            owner_id="local",
            conversation_id=conversation_id,
            interface_source=interface_source,
            state_store=state_store,
        )

        mcp_stacks[conversation_id] = stack

        return agent

    agent_service = AgentService(agent_factory)

    app = FastAPI(
        title="Burmalda API",
        description="Локальный API персонального ассистента Бурмалда",
        version="1.0.0",
    )

    app.state.agent_service = agent_service
    app.state.state_store = state_store

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    scheduler = ReminderScheduler(
        lambda reminder: logger.info(
            "Напоминание: %s",
            reminder.get("text", ""),
        )
    )

    @app.on_event("startup")
    async def startup():
        logger.info("Запуск веб-сервера Бурмалды")
        scheduler.start()

    @app.on_event("shutdown")
    async def shutdown():
        logger.info("Остановка веб-сервера Бурмалды")

        scheduler.stop()

        for stack in mcp_stacks.values():
            try:
                stack.close()
            except Exception:
                logger.exception("Ошибка закрытия MCP")

        mcp_stacks.clear()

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
        try:
            await agent_service.reset_conversation(
                conversation_id
            )

            return {
                "success": True,
                "conversation_id": conversation_id,
            }

        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail=str(error),
            )

        except Exception:
            logger.exception("Ошибка сброса диалога")

            raise HTTPException(
                status_code=500,
                detail="Не удалось очистить диалог",
            )

    return app


app = create_app()
