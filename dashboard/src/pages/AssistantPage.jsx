import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { aiApi } from "../api/client.js";
import { Icon } from "../components/Icon.jsx";
import { ErrorNote, SkeletonBlock } from "../components/ui.jsx";
import { formatDate } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

const SUGGESTIONS = [
  "Which posture issue happens most this week?",
  "Is my home desk better than my office desk?",
  "What time of day does my posture slip?",
  "Did recalibrating help?",
];

function Conversation({ id, onChanged }) {
  const conversation = useApi(() => aiApi.conversation(id), [id]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(null);
  const [error, setError] = useState(null);
  const endRef = useRef(null);
  const messages = conversation.data?.messages ?? [];

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, pending]);

  const send = async (text) => {
    const content = text.trim();
    if (!content || pending) return;
    setPending(content);
    setDraft("");
    setError(null);
    try {
      const saved = await aiApi.send(id, content);
      conversation.setData({ ...conversation.data, messages: [...messages, ...saved] });
      onChanged();
    } catch (e) {
      setError(e);
      setDraft(content); // give their words back so nothing is lost
    } finally {
      setPending(null);
    }
  };

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  };

  if (conversation.loading && !conversation.data) return <SkeletonBlock height={320} />;
  if (conversation.error && !conversation.data) return <ErrorNote error={conversation.error} />;

  return (
    <div className="chat">
      <ol className="messages" aria-live="polite" aria-busy={Boolean(pending)}>
        {messages.length === 0 && !pending && (
          <li className="chat-empty">
            <p>Ask about your posture history. Answers use your own numbers, worked out on the server; video is never involved.</p>
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" className="chip" onClick={() => send(s)}>{s}</button>
              ))}
            </div>
          </li>
        )}
        {messages.map((m) => (
          <li key={m.id} className={`message message-${m.role}`}>
            <span className="visually-hidden">{m.role === "user" ? "You:" : "ErgoAI:"}</span>
            {m.content}
          </li>
        ))}
        {pending && (
          <>
            <li className="message message-user">{pending}</li>
            <li className="message message-model message-pending">Looking at your data…</li>
          </>
        )}
        <li ref={endRef} aria-hidden="true" />
      </ol>
      <ErrorNote error={error} />
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(draft); }}>
        <label htmlFor="question" className="visually-hidden">Your question</label>
        <textarea id="question" rows={2} maxLength={1000} value={draft} placeholder="Ask about your posture…"
          onChange={(e) => setDraft(e.target.value)} onKeyDown={onKeyDown} disabled={Boolean(pending)} />
        <button type="submit" className="button button-primary" disabled={!draft.trim() || Boolean(pending)}>
          <Icon name="send" size={16} /> Send
        </button>
      </form>
      <p className="muted small">Enter sends, Shift+Enter adds a line. General ergonomic guidance, not medical advice.</p>
    </div>
  );
}

export function AssistantPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const list = useApi(() => aiApi.conversations(), []);
  const [creating, setCreating] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [error, setError] = useState(null);
  const currentId = conversationId ? Number(conversationId) : null;
  const current = list.data?.find((c) => c.id === currentId);

  useEffect(() => {
    // Open the most recent conversation by default.
    if (!currentId && list.data?.length) navigate(`/assistant/${list.data[0].id}`, { replace: true });
  }, [currentId, list.data, navigate]);

  useEffect(() => setConfirmingDelete(false), [currentId]);

  const create = async () => {
    setCreating(true);
    setError(null);
    try {
      const conversation = await aiApi.createConversation();
      list.reload();
      navigate(`/assistant/${conversation.id}`);
    } catch (e) {
      setError(e);
    } finally {
      setCreating(false);
    }
  };

  const remove = async () => {
    try {
      await aiApi.deleteConversation(currentId);
      setConfirmingDelete(false);
      list.reload();
      navigate("/assistant", { replace: true });
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="page assistant-page">
      <header className="page-head">
        <div>
          <h1>Assistant</h1>
          <p className="muted">Questions about your posture data, answered from your own analytics.</p>
        </div>
        <button type="button" className="button button-secondary" onClick={create} disabled={creating}>
          <Icon name="plus" size={16} /> New conversation
        </button>
      </header>
      <ErrorNote error={error || list.error} />

      <div className="assistant-layout">
        <nav className="conversation-list" aria-label="Conversations">
          {list.data?.length === 0 && <p className="muted small">No conversations yet.</p>}
          <ul>
            {list.data?.map((c) => (
              <li key={c.id}>
                <button type="button" className={`conversation-link${c.id === currentId ? " is-current" : ""}`}
                  aria-current={c.id === currentId ? "page" : undefined}
                  onClick={() => navigate(`/assistant/${c.id}`)}>
                  <span className="conversation-title">{c.title}</span>
                  <span className="muted small">{formatDate(c.updated_at, { day: "numeric", month: "short" })}</span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <section className="panel chat-panel" aria-label={current?.title ?? "Conversation"}>
          {currentId ? (
            <>
              <div className="chat-head">
                <h2>{current?.title ?? "Conversation"}</h2>
                {confirmingDelete ? (
                  <div className="row">
                    <span className="small">Delete "{current?.title}"?</span>
                    <button type="button" className="button button-danger button-small" onClick={remove}>Delete conversation</button>
                    <button type="button" className="button button-quiet button-small" onClick={() => setConfirmingDelete(false)}>Keep it</button>
                  </div>
                ) : (
                  <button type="button" className="icon-button" aria-label="Delete conversation" title="Delete conversation"
                    onClick={() => setConfirmingDelete(true)}>
                    <Icon name="trash" size={18} />
                  </button>
                )}
              </div>
              <Conversation key={currentId} id={currentId} onChanged={list.reload} />
            </>
          ) : (
            <div className="chat-empty">
              <h2>Start a conversation</h2>
              <p className="muted">Ask which issue happens most, when your posture slips, or which desk suits you best.</p>
              <button type="button" className="button button-primary" onClick={create} disabled={creating}>New conversation</button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
