import asyncio
import logging
import os

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from main import build_agent
from tools.reminders import ReminderScheduler, reminder_owner


logger = logging.getLogger("burmalda.telegram")


class BurmaldaTelegramBot:
    def __init__(self, token: str):
        self.token = token
        self.application: Application | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.scheduler: ReminderScheduler | None = None
        self.agents = {}
        self.stacks = {}
        self.locks = {}
        self.chat_ids = set()
        self.shared_owner_id = os.getenv("TELEGRAM_OWNER_ID")
        self.shared_chat_id = os.getenv("TELEGRAM_SHARED_CHAT_ID")

    async def post_init(self, application: Application):
        self.application = application
        self.loop = asyncio.get_running_loop()
        self.scheduler = ReminderScheduler(self._notify_reminder)
        self.scheduler.start()

    async def post_shutdown(self, application: Application):
        if self.scheduler is not None:
            self.scheduler.stop()

        for stack in self.stacks.values():
            stack.close()

        self.stacks.clear()
        self.agents.clear()

    def _get_agent(self, chat_id: int):
        if chat_id not in self.agents:
            agent, stack = build_agent(
                owner_id=self._owner_id_for_chat(chat_id),
                conversation_id="personal",
                interface_source="telegram",
                allow_file_edits=chat_id > 0 and self.shared_chat_id == str(chat_id),
            )
            self.agents[chat_id] = agent
            self.stacks[chat_id] = stack
            self.locks[chat_id] = asyncio.Lock()
        return self.agents[chat_id]

    def _owner_id_for_chat(self, chat_id: int) -> str:
        if self.shared_owner_id:
            return self.shared_owner_id
        if self.shared_chat_id == str(chat_id):
            return "local"
        return str(chat_id)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_chat is None or update.message is None:
            return

        self.chat_ids.add(update.effective_chat.id)
        await update.message.reply_text(
            "Бурмалда на связи. Напиши запрос обычным сообщением.\n"
            "Команды: /reset — начать новый диалог, /help — помощь."
        )

    async def help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.message is not None:
            await update.message.reply_text(
                "Я умею работать с напоминаниями, календарём, GitHub, "
                "расписанием ТГУ и файлами проекта."
            )

    async def reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_chat is None or update.message is None:
            return

        self.chat_ids.add(update.effective_chat.id)
        agent = self._get_agent(update.effective_chat.id)
        agent.reset()
        await update.message.reply_text("Контекст диалога очищен.")

    async def message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_chat is None or update.message is None:
            return

        text = update.message.text
        if not text:
            return

        chat_id = update.effective_chat.id
        self.chat_ids.add(chat_id)
        agent = self._get_agent(chat_id)

        async with self.locks[chat_id]:
            try:
                response = await asyncio.to_thread(
                    self._run_agent_for_chat,
                    agent,
                    chat_id,
                    text,
                )
            except Exception as error:
                logger.exception("telegram_request_failed")
                response = f"Ошибка: {error}"

        await self._send_text(chat_id, response)

    def _run_agent_for_chat(self, agent, chat_id: int, text: str):
        owner_id = self.shared_owner_id or str(chat_id)
        with reminder_owner(owner_id):
            return agent.run(text)

    async def _send_text(self, chat_id: int, text: str):
        if self.application is None:
            return

        for offset in range(0, len(text), 4000):
            await self.application.bot.send_message(
                chat_id=chat_id,
                text=text[offset:offset + 4000],
            )

    def _notify_reminder(self, reminder: dict):
        if self.loop is None:
            return

        owner_id = reminder.get("owner_id")
        if self.shared_owner_id and owner_id == self.shared_owner_id:
            future = asyncio.run_coroutine_threadsafe(
                self._broadcast(f"⏰ Напоминание: {reminder['text']}"),
                self.loop,
            )
        elif owner_id == "local" and self.shared_chat_id:
            future = asyncio.run_coroutine_threadsafe(
                self._send_text(
                    int(self.shared_chat_id),
                    f"⏰ Напоминание: {reminder['text']}",
                ),
                self.loop,
            )
        elif owner_id in (None, "local"):
            return
        else:
            future = asyncio.run_coroutine_threadsafe(
                self._send_text(
                    int(owner_id),
                    f"⏰ Напоминание: {reminder['text']}",
                ),
                self.loop,
            )
        future.add_done_callback(self._log_notification_error)

    async def _broadcast(self, text: str):
        for chat_id in tuple(self.chat_ids):
            await self._send_text(chat_id, text)

    @staticmethod
    def _log_notification_error(future):
        try:
            future.result()
        except Exception:
            logger.exception("telegram_reminder_notification_failed")

    def run(self):
        application = (
            Application.builder()
            .token(self.token)
            .post_init(self.post_init)
            .post_shutdown(self.post_shutdown)
            .build()
        )
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("help", self.help))
        application.add_handler(CommandHandler("reset", self.reset))
        application.add_handler(CommandHandler(
            ["approve_edit", "reject_edit", "approve_command", "reject_command"],
            self.message,
        ))
        application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.message)
        )
        application.run_polling()


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN не настроен. Добавьте токен в .env."
        )

    BurmaldaTelegramBot(token).run()


if __name__ == "__main__":
    main()
