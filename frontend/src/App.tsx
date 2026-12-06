import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  LibraryBig,
  LogOut,
  MessageSquareText,
  Network,
  Settings,
  X,
} from "lucide-react";
import { AskPanel } from "./components/AskPanel";
import { NeuralBackground } from "./components/NeuralBackground";
import { AuthScreen } from "./components/AuthScreen";
import { CardModal } from "./components/CardModal";
import { GraphExplorer } from "./components/GraphExplorer";
import { JobsTable } from "./components/JobsTable";
import { LLMSettingsPanel } from "./components/LLMSettingsPanel";
import { UploadZone } from "./components/UploadZone";
import { api, humanizeError, refreshAccessToken } from "./lib/api";
import type { KnowledgeCard, StoredJob, User } from "./types";
import { readPreferences, savePreferences, type Preferences } from "./lib/preferences";

type View = "library" | "graph" | "ask" | "settings";

type OpenCard = {
  card: KnowledgeCard;
  job: StoredJob;
};

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [view, setView] = useState<View>("library");
  const [preferences, setPreferences] = useState(readPreferences);
  function updatePreferences(value: Preferences) { setPreferences(value); savePreferences(value); }
  const [jobs, setJobs] = useState<StoredJob[]>([]);
  const [uploading, setUploading] = useState(false);
  const [deletingJobIds, setDeletingJobIds] = useState<Set<string>>(new Set());
  const [openCard, setOpenCard] = useState<OpenCard | null>(null);
  const [notice, setNotice] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  useEffect(() => { window.scrollTo({ top: 0, behavior: "instant" }); }, [view]);

  async function loadUser() {
    const currentUser = await api.me();
    setUser(currentUser);
  }

  useEffect(() => {
    async function bootstrap() {
      try {
        await refreshAccessToken();
        await loadUser();
      } catch {
        setUser(null);
      } finally {
        setInitializing(false);
      }
    }
    void bootstrap();
  }, []);

  useEffect(() => {
    let cancelled = false;
    if (!user) {
      setJobs([]);
      return () => { cancelled = true; };
    }
    void api.listDocuments()
      .then((documents) => {
        if (!cancelled) setJobs(documents);
      })
      .catch((error) => {
        if (!cancelled) {
          setJobs([]);
          setNotice({ kind: "error", text: humanizeError(error) });
        }
      });
    return () => { cancelled = true; };
  }, [user]);

  const activeJobIds = useMemo(
    () => jobs.filter((job) => job.status === "queued" || job.status === "running").map((job) => job.id).join(","),
    [jobs],
  );

  useEffect(() => {
    if (!activeJobIds) return;
    const ids = activeJobIds.split(",");
    const timer = window.setInterval(async () => {
      const updates = await Promise.allSettled(ids.map((id) => api.getJob(id)));
      setJobs((current) => current.map((job) => {
        const index = ids.indexOf(job.id);
        const update = updates[index];
        return update?.status === "fulfilled" ? { ...job, ...update.value } : job;
      }));
    }, 3500);
    return () => window.clearInterval(timer);
  }, [activeJobIds]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), 4500);
    return () => window.clearTimeout(timer);
  }, [notice]);

  async function upload(files: File[]) {
    setUploading(true);
    try {
      const response = await api.upload(files);
      const created = Array.isArray(response) ? response : [response];
      const now = new Date().toISOString();
      setJobs((current) => [
        ...created.map((job, index) => ({
          ...job,
          filename: files[index]?.name ?? "Документ",
          created_at: now,
        })),
        ...current,
      ]);
      try {
        setJobs(await api.listDocuments());
      } catch {
      }
      setNotice({ kind: "success", text: created.length === 1 ? "Документ принят в обработку" : `${created.length} документов приняты в обработку` });
    } catch (error) {
      setNotice({ kind: "error", text: humanizeError(error) });
      throw error;
    } finally {
      setUploading(false);
    }
  }

  async function openKnowledgeCard(job: StoredJob) {
    try {
      setOpenCard({ card: await api.getCard(job.id), job });
    } catch (error) {
      setNotice({ kind: "error", text: humanizeError(error) });
    }
  }

  function openGraphCard(card: KnowledgeCard) {
    setOpenCard({
      card,
      job: {
        id: card.job_id,
        document_version_id: card.document_version_id,
        filename: card.filename,
        created_at: "",
        status: "completed",
        stage: null,
        attempt: 1,
        pipeline_version: "graph",
        error_message: null,
        started_at: null,
        finished_at: null,
      },
    });
  }

  async function retry(job: StoredJob) {
    try {
      const updated = await api.retryJob(job.id);
      setJobs((current) => current.map((item) => item.id === job.id ? { ...item, ...updated } : item));
      setNotice({ kind: "success", text: "Повторная обработка запланирована" });
    } catch (error) {
      setNotice({ kind: "error", text: humanizeError(error) });
    }
  }

  async function download(job: StoredJob) {
    try {
      await api.download(`/api/v1/ingestion/jobs/${job.id}/original`, job.filename);
    } catch (error) {
      setNotice({ kind: "error", text: humanizeError(error) });
    }
  }

  async function deleteDocument(job: StoredJob) {
    if (!window.confirm(`Удалить «${job.filename}» из базы знаний?`)) return;
    setDeletingJobIds((current) => new Set(current).add(job.id));
    try {
      await api.deleteDocument(job.id);
      setJobs((current) => current.filter((item) => item.id !== job.id));
      setOpenCard((current) => current?.job.id === job.id ? null : current);
      setNotice({ kind: "success", text: "Документ удалён из базы знаний" });
    } catch (error) {
      setNotice({ kind: "error", text: humanizeError(error) });
    } finally {
      setDeletingJobIds((current) => {
        const next = new Set(current);
        next.delete(job.id);
        return next;
      });
    }
  }

  async function logout() {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setView("library");
    }
  }

  const completed = jobs.filter((job) => job.status === "completed").length;
  const processing = jobs.filter((job) => job.status === "queued" || job.status === "running").length;
  const documentWord = new Intl.PluralRules("ru").select(jobs.length);
  const documentLabel = documentWord === "one" ? "документ" : documentWord === "few" ? "документа" : "документов";

  if (initializing) {
    return (
      <div className="app-loading">
        <span className="brand-mark"><Network size={23} /></span>
        <strong>CoWo</strong>
        <i />
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={loadUser} />;
  }

  return (
    <div className="app-shell">
      <header className="reference-header">
        <div className="reference-brand"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 4 3.5 19h17L12 4Z" stroke="#8797a7" strokeWidth="1.2" /><circle cx="12" cy="4" r="3.2" fill="#abcbe8" /><circle cx="3.5" cy="19" r="2.7" fill="#dce0e5" /><circle cx="20.5" cy="19" r="2.7" fill="#dce0e5" /></svg><strong>CoWO</strong></div>
        <nav aria-label="Разделы">
          <button className={view === "library" ? "active" : ""} onClick={() => setView("library")}>Документы</button>
          <button className={view === "ask" ? "active" : ""} onClick={() => setView("ask")}>Чат</button>
          <button className={view === "graph" ? "active" : ""} onClick={() => setView("graph")}>Граф</button>
        </nav>
        <div className="reference-account"><button className={`icon-button ${view === "settings" ? "is-active" : ""}`} onClick={() => setView("settings")} aria-label="Настройки" title="Настройки"><Settings size={18} /></button><button className="icon-button" onClick={logout} aria-label="Выйти" title="Выйти"><LogOut size={18} /></button></div>
      </header>
      <main className="workspace">
        <header className="mobile-header">
          <div className="brand"><span className="brand-mark"><Network size={19} /></span><span>CoWo</span></div>
          <button className="icon-button" onClick={logout} aria-label="Выйти"><LogOut size={18} /></button>
        </header>

        {view === "library" ? (
          <div className="library-view">
            <NeuralBackground animated={preferences.animateSignals} labels={jobs.filter((job) => job.status === "completed").slice(0, 6).map((job) => job.filename)} />
            <header className="library-reference-heading"><h1>Корпус знаний</h1><p>{jobs.length} {documentLabel} · {completed} обработано{processing ? ` · ${processing} в работе` : ""}</p></header>
            <div className="library-grid">
              <UploadZone loading={uploading} onUpload={upload} />
              <JobsTable
                jobs={jobs}
                onOpen={openKnowledgeCard}
                onRetry={retry}
                onDownload={download}
                onDelete={deleteDocument}
                deletingJobIds={deletingJobIds}
              />
            </div>
          </div>
        ) : view === "graph" ? <GraphExplorer key={user.id} onOpenCard={openGraphCard} preferences={preferences} revision={jobs.filter((job) => job.status === "completed").map((job) => job.id).join(",")} processing={processing > 0} /> : view === "settings" ? <LLMSettingsPanel preferences={preferences} onPreferencesChange={updatePreferences} /> : <AskPanel preferences={preferences} />}

        <nav className="mobile-nav" aria-label="Мобильная навигация">
          <button className={view === "library" ? "is-active" : ""} onClick={() => setView("library")}><LibraryBig size={19} /><span>Библиотека</span></button>
          <button className={view === "graph" ? "is-active" : ""} onClick={() => setView("graph")}><Network size={19} /><span>Граф</span></button>
          <button className={view === "ask" ? "is-active" : ""} onClick={() => setView("ask")}><MessageSquareText size={19} /><span>Спросить</span></button>
        </nav>
      </main>

      {openCard && (
        <CardModal
          card={openCard.card}
          filename={openCard.job.filename}
          onClose={() => setOpenCard(null)}
          onDownload={() => download(openCard.job)}
        />
      )}

      {notice && (
        <div className={`toast toast--${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
          {notice.kind === "success" ? <CheckCircle2 size={19} /> : <X size={19} />}
          <span>{notice.text}</span>
          <button onClick={() => setNotice(null)} aria-label="Закрыть"><X size={16} /></button>
        </div>
      )}
    </div>
  );
}
