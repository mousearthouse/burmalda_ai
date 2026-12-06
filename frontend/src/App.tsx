
import { useState, useRef, useEffect, type KeyboardEvent } from "react";
import {
  Send,
  Bot,
  User,
  Plus,
  Trash2,
  Sparkles,
  Menu,
  X,
} from "lucide-react";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const CONVERSATION_ID = "personal";

type MessageRole = "user" | "assistant";

interface FileEditPreview {
  edit_id: number;
  path: string;
  operation: "create" | "edit";
  diff: string;
}

interface ShellCommandPreview {
  operation: "shell";
  command_id: number;
  command: string;
  cwd: string;
  timeout_seconds: number;
}

type ApprovalPreview = FileEditPreview | ShellCommandPreview;

interface Message {
  role: MessageRole;
  content: string;
  approvals?: ApprovalPreview[];
}

interface ChatResponse {
  conversation_id: string;
  response: string;
  approvals?: ApprovalPreview[];
}

function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [decidedApprovals, setDecidedApprovals] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function sendMessage(message: string, approvalKey?: string) {
    const text = message.trim();
    if (!text || loading) return;

    setError("");
    if (approvalKey === undefined) setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    try {
      const response = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: CONVERSATION_ID,
          message: text,
        }),
      });

      const data: ChatResponse | { detail?: string } =
        await response.json();

      if (!response.ok) {
        throw new Error(
          "detail" in data
            ? data.detail || "Ошибка сервера"
            : "Не удалось получить ответ"
        );
      }

      if (!("response" in data)) {
        throw new Error("Сервер вернул некорректный ответ");
      }

      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.response, approvals: data.approvals },
      ]);
      if (approvalKey !== undefined) {
        setDecidedApprovals((prev) => [...prev, approvalKey]);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Ошибка соединения с сервером"
      );
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  async function resetChat() {
    if (loading) return;

    const confirmed = window.confirm("Очистить историю этого диалога?");
    if (!confirmed) return;

    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/conversations/${CONVERSATION_ID}/reset`,
        { method: "POST" }
      );

      if (!response.ok) {
        throw new Error("Не удалось очистить диалог");
      }

      setMessages([]);
      setDecidedApprovals([]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Ошибка очистки диалога"
      );
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage(input);
    }
  }

  return (
    <div className="app">
      <aside className={`sidebar ${sidebarOpen ? "open" : "closed"}`}>
        <div className="sidebar-header">
          <div className="brand">
            <div className="brand-icon">
              <Sparkles size={21} />
            </div>
            <span>Бурмалда</span>
          </div>

          <button
            className="icon-button mobile-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Закрыть меню"
          >
            <X size={19} />
          </button>
        </div>

        <button className="new-chat-button" onClick={() => void resetChat()}>
          <Plus size={18} />
          <span>Новый диалог</span>
        </button>

        <div className="sidebar-section">
          <div className="sidebar-label">РАБОЧЕЕ ПРОСТРАНСТВО</div>
          <div className="conversation-item active">
            <Bot size={17} />
            <span>Личный помощник</span>
          </div>
        </div>

        <div className="sidebar-footer">
          <div className="status-dot" />
          <span>Локальный сервер</span>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <button
            className="icon-button menu-button"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label="Открыть меню"
          >
            <Menu size={20} />
          </button>

          <div className="topbar-title">
            <span>Бурмалда</span>
            <span className="model-label">AI-ассистент</span>
          </div>

          <button
            className="icon-button reset-button"
            onClick={() => void resetChat()}
            disabled={loading}
            title="Очистить диалог"
            aria-label="Очистить диалог"
          >
            <Trash2 size={18} />
          </button>
        </header>

        <section className="chat-area">
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="welcome-icon">
                <Sparkles size={30} />
              </div>

              <h1>Привет! Я Бурмалда.</h1>
              <p>
                Твой персональный ИИ-ассистент. Чем займёмся сегодня?
              </p>

              <div className="suggestions">
                {[
                  "Какая сейчас погода?",
                  "Помоги составить план на день",
                  "Найди информацию в интернете",
                ].map((suggestion) => (
                  <button
                    key={suggestion}
                    className="suggestion"
                    onClick={() => {
                      setInput(suggestion);
                      inputRef.current?.focus();
                    }}
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="messages">
              {messages.map((message, index) => (
                <div
                  className={`message-row ${message.role}`}
                  key={`${index}-${message.role}`}
                >
                  <div className="message-avatar">
                    {message.role === "assistant" ? (
                      <Bot size={18} />
                    ) : (
                      <User size={18} />
                    )}
                  </div>

                  <div className="message-content">
                    <div className="message-author">
                      {message.role === "assistant" ? "Бурмалда" : "Вы"}
                    </div>
                    {message.approvals?.length ? (
                      message.approvals.map((preview) => {
                        const isShell = preview.operation === "shell";
                        const id = isShell ? preview.command_id : preview.edit_id;
                        const key = `${isShell ? "command" : "edit"} ${id}`;
                        return (
                          <section className="approval-card" key={key}>
                            {isShell ? (
                              <>
                                <div>Shell-команда #{id}</div>
                                <div>Рабочая папка <strong>{preview.cwd}</strong></div>
                                <div>Тайм-аут {preview.timeout_seconds} с</div>
                                <pre className="approval-preview">{preview.command}</pre>
                              </>
                            ) : (
                              <>
                                <div>
                                  {preview.operation === "create" ? "Создание" : "Правка"} файла{" "}
                                  <strong>{preview.path}</strong> · #{id}
                                </div>
                                <pre className="approval-preview">{preview.diff || "Пустой файл"}</pre>
                              </>
                            )}
                            {!decidedApprovals.includes(key) && (
                              <div className="approval-actions">
                                <button
                                  type="button"
                                  disabled={loading}
                                  onClick={() => void sendMessage(`/approve_${key}`, key)}
                                >
                                  Подтвердить
                                </button>
                                <button
                                  type="button"
                                  disabled={loading}
                                  onClick={() => void sendMessage(`/reject_${key}`, key)}
                                >
                                  Отклонить
                                </button>
                              </div>
                            )}
                          </section>
                        );
                      })
                    ) : (
                      <div className="message-text">{message.content}</div>
                    )}
                  </div>
                </div>
              ))}

              {loading && (
                <div className="message-row assistant">
                  <div className="message-avatar">
                    <Bot size={18} />
                  </div>
                  <div className="message-content">
                    <div className="message-author">Бурмалда</div>
                    <div className="typing">
                      <span />
                      <span />
                      <span />
                    </div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          )}

          {error && <div className="error-message">{error}</div>}
        </section>

        <footer className="composer-area">
          <form
            className="composer"
            onSubmit={(event) => {
              event.preventDefault();
              void sendMessage(input);
            }}
          >
            <textarea
              ref={inputRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Напиши сообщение Бурмалды..."
              rows={1}
              disabled={loading}
            />

            <button
              className="send-button"
              type="submit"
              disabled={!input.trim() || loading}
              aria-label="Отправить сообщение"
            >
              <Send size={18} />
            </button>
          </form>

          <div className="composer-hint">
            Enter — отправить · Shift + Enter — новая строка
          </div>
        </footer>
      </main>
    </div>
  );
}

export default App;
