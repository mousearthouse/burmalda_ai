
import asyncio
import logging
from collections.abc import Callable

from core.agent import Agent, AgentReply

logger = logging.getLogger("burmalda.agent_service")


class AgentService:
    def __init__(
        self,
        agent_factory: Callable[[str, str], Agent],
    ):
        self.agent_factory = agent_factory
        self.agents: dict[str, Agent] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self._agents_lock = asyncio.Lock()

    async def _get_lock(self, conversation_id: str):
        async with self._agents_lock:
            if conversation_id not in self.locks:
                self.locks[conversation_id] = asyncio.Lock()

            return self.locks[conversation_id]

    async def _get_agent(self, conversation_id: str) -> Agent:
        async with self._agents_lock:
            if conversation_id not in self.agents:
                self.agents[conversation_id] = self.agent_factory(
                    conversation_id,
                    "web",
                )

            return self.agents[conversation_id]

    async def send_message(
        self,
        conversation_id: str,
        message: str,
    ) -> AgentReply:
        conversation_id = conversation_id.strip()
        message = message.strip()

        if not conversation_id:
            raise ValueError("conversation_id не может быть пустым")

        if not message:
            raise ValueError("Сообщение не может быть пустым")

        lock = await self._get_lock(conversation_id)

        async with lock:
            agent = await self._get_agent(conversation_id)

            logger.info(
                "Обработка сообщения: conversation_id=%s",
                conversation_id,
            )

            try:
                result = await asyncio.to_thread(
                    agent.run_turn,
                    message,
                )
                return result

            except Exception:
                logger.exception(
                    "Ошибка агента: conversation_id=%s",
                    conversation_id,
                )
                raise

    async def reset_conversation(self, conversation_id: str):
        conversation_id = conversation_id.strip()

        if not conversation_id:
            raise ValueError("conversation_id не может быть пустым")

        lock = await self._get_lock(conversation_id)

        async with lock:
            # Создаём Agent даже после перезапуска сервера,
            # чтобы reset очистил историю в SQLite.
            agent = await self._get_agent(conversation_id)

            await asyncio.to_thread(agent.reset)
