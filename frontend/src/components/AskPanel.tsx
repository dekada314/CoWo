import { FormEvent, KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, BookOpen, Download, History, LoaderCircle, MessageSquareText, Plus, Sparkles, Trash2, X } from "lucide-react";
import { api, humanizeError } from "../lib/api";
import type { Answer, ChatSession } from "../types";
import type { Preferences } from "../lib/preferences";
import { NeuralBackground } from "./NeuralBackground";

const suggestions = ["Какие главные идеи объединяют документы?", "Объясни ключевые концепции простыми словами", "Какие темы требуют дополнительного исследования?"];

export function AskPanel({ preferences }: { preferences: Preferences }) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const activeSession = useMemo(() => sessions.find((session) => session.id === activeSessionId) ?? null, [sessions, activeSessionId]);
  const messages = activeSession?.messages ?? [];
  const lastAssistantId = [...messages].reverse().find((message) => message.role === "assistant")?.id;

  useEffect(() => {
    let cancelled = false;
    api.getChatSessions().then((loaded) => {
      if (cancelled) return;
      setSessions(loaded);
      if (loaded[0]) setActiveSessionId(loaded[0].id);
    }).catch((e) => { if (!cancelled) setError(humanizeError(e)); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages.length, pendingQuestion, loading]);

  function startNewChat() {
    setActiveSessionId(null);
    setAnswer(null);
    setQuestion("");
    setError("");
    textareaRef.current?.focus();
  }

  async function deleteSession(id: string) {
    try {
      await api.deleteChatSession(id);
      const next = sessions.filter((session) => session.id !== id);
      setSessions(next);
      if (activeSessionId === id) {
        setActiveSessionId(next[0]?.id ?? null);
        setAnswer(null);
      }
    } catch (e) { setError(humanizeError(e)); }
  }

  async function ask(event?: FormEvent) {
    event?.preventDefault();
    const text = question.trim();
    if (!text || loading) return;
    setLoading(true);
    setPendingQuestion(text);
    setQuestion("");
    setError("");
    try {
      const result = await api.ask(text, activeSessionId ?? undefined);
      setAnswer(result);
      const loaded = await api.getChatSessions();
      setSessions(loaded);
      if (result.session_id) setActiveSessionId(result.session_id);
    } catch (e) {
      setQuestion(text);
      setError(humanizeError(e));
    } finally {
      setPendingQuestion("");
      setLoading(false);
      textareaRef.current?.focus();
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (preferences.enterToSend && event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void ask();
    }
  }

  async function downloadSource(url: string, filename: string) {
    try { await api.download(url, filename); } catch (e) { setError(humanizeError(e)); }
  }

  return <div className={`chat-layout chat-layout--redesigned ${historyOpen ? "history-open" : ""}`}>
    <div className="chat-tools"><button className="icon-button" aria-label={historyOpen ? "Закрыть историю" : "История диалогов"} aria-expanded={historyOpen} onClick={() => setHistoryOpen(!historyOpen)}>{historyOpen ? <X size={18} /> : <History size={18} />}</button><button className="icon-button" aria-label="Новый диалог" onClick={startNewChat} disabled={loading}><Plus size={18} /></button></div>
    <aside className="chat-history" aria-label="Диалоги" hidden={!historyOpen}>
      <div className="chat-history-heading"><div><span className="chat-history-kicker">ВАША БАЗА ЗНАНИЙ</span><h1>Диалоги</h1></div><MessageSquareText size={18} /></div>
      <button type="button" className="chat-new-button" onClick={startNewChat} disabled={loading}><Plus size={17} /> Новый диалог</button>
      <div className="chat-history-label">ИСТОРИЯ</div>
      <div className="chat-session-list">
        {sessions.map((session) => <div key={session.id} className={`chat-session-row ${session.id === activeSessionId ? "chat-session-row--active" : ""}`}>
          <button type="button" className="chat-session-select" disabled={loading} onClick={() => { setActiveSessionId(session.id); setAnswer(null); setError(""); }}><MessageSquareText size={16} /><span>{session.title || "Новый диалог"}</span></button>
          <button type="button" className="chat-session-delete" disabled={loading} aria-label={`Удалить диалог ${session.title || "Новый диалог"}`} onClick={() => void deleteSession(session.id)}><Trash2 size={15} /></button>
        </div>)}
        {!sessions.length && <p className="chat-history-empty">Ваши диалоги появятся здесь</p>}
      </div>
    </aside>
    <section className="chat-thread" aria-label="Чат с базой знаний">
      <header className="chat-thread-header"><div><span className="chat-header-icon"><Sparkles size={17} /></span><span><strong>Спросить базу</strong><small>Ответы по вашим документам</small></span></div><span className="chat-header-status"><i /> База знаний</span></header>
      <div className="chat-messages" role="log" aria-live="polite">
        {!messages.length && !pendingQuestion && <div className="chat-welcome"><span className="chat-welcome-icon"><Sparkles size={24} /></span><p className="chat-welcome-kicker">ВАШ ПОМОЩНИК ПО ЗНАНИЯМ</p><h2>О чём хотите узнать?</h2><p>Задайте вопрос по загруженным документам.<br />Я найду связи и покажу источники.</p><div className="chat-suggestions">{suggestions.map((suggestion) => <button type="button" key={suggestion} onClick={() => { setQuestion(suggestion); textareaRef.current?.focus(); }}><span>{suggestion}</span><ArrowUp size={15} /></button>)}</div></div>}
        {messages.map((message) => <div key={message.id} className={`chat-message chat-message--${message.role}`}>
          {message.role === "assistant" && <span className="chat-agent-avatar"><Sparkles size={15} /></span>}
          <div className="chat-message-content">{message.role === "assistant" && <strong className="chat-message-author">CoWo</strong>}{message.id === lastAssistantId && answer?.session_id === activeSessionId && <div className="answer-network"><NeuralBackground animated={preferences.animateSignals} labels={answer.evidence_paths.flatMap((path) => path.concepts).filter((name, i, all) => all.indexOf(name) === i).slice(0, 5)} /><span>Ответ собран · {answer.citations.length} источников</span></div>}<div className="chat-message-text">{message.content}</div>
            {message.id === lastAssistantId && answer && answer.session_id === activeSessionId && answer.citations.length > 0 && <details className="chat-sources"><summary><BookOpen size={15} /> Источники <span>{answer.citations.length}</span></summary><div className="chat-sources-list">{answer.citations.map((citation, index) => <div className="chat-source" key={citation.card_id}><span>{index + 1}</span><div><p>{citation.summary}</p>{answer.evidence_paths.filter((path) => path.job_id === citation.job_id && path.concepts.length > 0).map((path, pathIndex) => <small className="chat-source-path" key={pathIndex}>{path.concepts.join(" → ")}</small>)}</div><button type="button" className="icon-button" aria-label="Скачать источник" onClick={() => void downloadSource(citation.original_url, `source-${index + 1}`)}><Download size={16} /></button></div>)}</div></details>}
          </div>
        </div>)}
        {pendingQuestion && <div className="chat-message chat-message--user"><div className="chat-message-content"><div className="chat-message-text">{pendingQuestion}</div></div></div>}
        {loading && <div className="chat-message chat-message--assistant"><div className="chat-message-content"><div className="answer-network"><NeuralBackground animated={preferences.animateSignals} /><span>Изучаю документы и связи…</span></div></div></div>}
        <div ref={endRef} />
      </div>
      <div className="chat-composer-wrap">{error && <div className="inline-alert" role="alert">{error}</div>}<form className="chat-composer" onSubmit={ask}><label className="sr-only" htmlFor="chat-question">Ваш вопрос</label><textarea ref={textareaRef} id="chat-question" value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={handleKeyDown} placeholder="Спросите о документах…" rows={2} maxLength={4000} /><div className="chat-composer-bottom"><span>{preferences.enterToSend ? "Enter — отправить · Shift + Enter — новая строка" : "Enter — новая строка"}</span><button type="submit" disabled={!question.trim() || loading} aria-label="Отправить вопрос">{loading ? <LoaderCircle size={18} className="spin" /> : <ArrowUp size={19} />}</button></div></form></div>
    </section>
  </div>;
}
