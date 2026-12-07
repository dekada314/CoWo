import { useEffect, useState } from "react";
import { KeyRound, LoaderCircle, RotateCcw, Save, Server } from "lucide-react";
import { api, humanizeError } from "../lib/api";
import type { LLMProvider, LLMSettings } from "../types";
import type { Preferences } from "../lib/preferences";

const providerNames: Record<LLMProvider, string> = {
  system: "Системные настройки",
  openai: "OpenAI",
  gemini: "Google Gemini",
  ollama: "Локальная Ollama",
  custom: "OpenAI-совместимый API",
};

export function LLMSettingsPanel({ preferences, onPreferencesChange }: { preferences: Preferences; onPreferencesChange: (value: Preferences) => void }) {
  const [settings, setSettings] = useState<LLMSettings | null>(null);
  const [provider, setProvider] = useState<LLMProvider>("system");
  const [baseUrl, setBaseUrl] = useState("");
  const [analystModel, setAnalystModel] = useState("");
  const [responderModel, setResponderModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [embeddingApiKey, setEmbeddingApiKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  function apply(value: LLMSettings) {
    setSettings(value);
    setProvider(value.provider);
    setBaseUrl(value.provider === "custom" ? value.base_url : "");
    setAnalystModel(value.analyst_model);
    setResponderModel(value.responder_model);
    setApiKey("");
    setEmbeddingApiKey("");
  }

  useEffect(() => {
    api.getLLMSettings()
      .then(apply)
      .catch((error) => setMessage({ kind: "error", text: humanizeError(error) }))
      .finally(() => setLoading(false));
  }, []);

  function selectProvider(value: LLMProvider) {
    setProvider(value);
    if (value === "openai") {
      setAnalystModel("gpt-4.1-mini");
      setResponderModel("gpt-4.1-mini");
    } else if (value === "gemini") {
      setAnalystModel("gemini-2.5-flash");
      setResponderModel("gemini-2.5-flash");
    } else if (value === "ollama") {
      setAnalystModel("qwen3:8b");
      setResponderModel("qwen3:8b");
    }
  }

  async function save() {
    if (provider === "system") return;
    setSaving(true);
    setMessage(null);
    try {
      const value = await api.updateLLMSettings({
        provider,
        base_url: provider === "custom" ? baseUrl : null,
        analyst_model: analystModel,
        responder_model: responderModel,
        api_key: apiKey || null,
        embedding_api_key: embeddingApiKey || null,
      });
      apply(value);
      setMessage({ kind: "success", text: "Настройки моделей сохранены" });
    } catch (error) {
      setMessage({ kind: "error", text: humanizeError(error) });
    } finally {
      setSaving(false);
    }
  }

  async function reset() {
    setSaving(true);
    setMessage(null);
    try {
      apply(await api.resetLLMSettings());
      setMessage({ kind: "success", text: "Включены системные настройки" });
    } catch (error) {
      setMessage({ kind: "error", text: humanizeError(error) });
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <div className="settings-state"><LoaderCircle className="spin" size={24} /> Загружаем настройки</div>;
  }

  return (
    <div className="settings-view">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Параметры приложения</p>
          <h1>Настройки</h1>
          <p>Интерфейс, модели и подключение к вашей базе знаний.</p>
        </div>
      </header>

      {message && <div className={`settings-message settings-message--${message.kind}`}>{message.text}</div>}

      <section className="settings-card interface-settings">
        <div className="settings-card-heading"><div><h2>Интерфейс</h2><p>Эти параметры сохраняются в текущем браузере.</p></div></div>
        {([
          ["animateSignals", "Анимация сигналов", "Движение импульсов между нейронами. Учитывает системное уменьшение движения."],
          ["graphLabels", "Подписи всех узлов", "Показывать названия концепций без наведения."],
          ["enterToSend", "Отправка по Enter", "Shift + Enter — новая строка. Если выключено, Enter добавляет строку."],
        ] as const).map(([key, title, description]) => <label className="preference-row" key={key}><span><strong>{title}</strong><small>{description}</small></span><input type="checkbox" role="switch" checked={preferences[key]} onChange={(event) => onPreferencesChange({ ...preferences, [key]: event.target.checked })} /></label>)}
      </section>

      <section className="settings-card">
        <div className="settings-card-heading">
          <span><Server size={20} /></span>
          <div><h2>Генеративные модели</h2><p>Используются аналитиком и агентом-ответчиком.</p></div>
        </div>
        <label>
          <span>Провайдер</span>
          <select value={provider} onChange={(event) => selectProvider(event.target.value as LLMProvider)}>
            {settings?.provider === "system" && <option value="system">Системные настройки</option>}
            <option value="openai">OpenAI</option>
            <option value="gemini">Google Gemini</option>
            <option value="ollama">Локальная Ollama</option>
            <option value="custom">OpenAI-совместимый API</option>
          </select>
        </label>
        {provider === "custom" && (
          <label>
            <span>Base URL</span>
            <input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder="https://api.example.com/v1" />
            <small>Произвольный endpoint должен использовать HTTPS.</small>
          </label>
        )}
        {provider === "ollama" && (
          <div className="settings-note">Ollama должна быть доступна на хосте по порту 11434. Из Docker используется адрес <code>host.docker.internal</code>.</div>
        )}
        <div className="settings-columns">
          <label>
            <span>Модель аналитика</span>
            <input value={analystModel} onChange={(event) => setAnalystModel(event.target.value)} />
          </label>
          <label>
            <span>Модель ответчика</span>
            <input value={responderModel} onChange={(event) => setResponderModel(event.target.value)} />
          </label>
        </div>
        {provider !== "ollama" && provider !== "system" && (
          <label>
            <span>API-ключ</span>
            <div className="secret-input"><KeyRound size={17} /><input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={settings?.has_api_key ? "Ключ сохранён — оставьте пустым без изменений" : "Введите API-ключ"} autoComplete="off" /></div>
          </label>
        )}
      </section>

      <section className="settings-card">
        <div className="settings-card-heading">
          <span><KeyRound size={20} /></span>
          <div><h2>Embedding-модель</h2><p>Единая для всего графа, чтобы векторы оставались совместимыми.</p></div>
        </div>
        <div className="embedding-summary">
          <div><span>Модель</span><strong>{settings?.embedding.model}</strong></div>
          <div><span>Размерность</span><strong>{settings?.embedding.dimensions}</strong></div>
          <div><span>Endpoint</span><strong>{settings?.embedding.base_url}</strong></div>
        </div>
        <label>
          <span>Пользовательский ключ к embedding API</span>
          <div className="secret-input"><KeyRound size={17} /><input type="password" value={embeddingApiKey} onChange={(event) => setEmbeddingApiKey(event.target.value)} placeholder={settings?.has_embedding_api_key ? "Ключ доступен — оставьте пустым без изменений" : "Необязательно для локальной модели"} autoComplete="off" /></div>
          <small>Endpoint и модель задаются системой. Смена embedding-модели требует полного перестроения графа.</small>
        </label>
      </section>

      <div className="settings-actions">
        <button className="button button--secondary" onClick={() => void reset()} disabled={saving || provider === "system"}><RotateCcw size={17} /> Сбросить</button>
        <button className="button button--dark" onClick={() => void save()} disabled={saving || provider === "system"}>{saving ? <LoaderCircle className="spin" size={17} /> : <Save size={17} />} Сохранить</button>
      </div>
      {provider !== "system" && <p className="settings-provider-url">Активный провайдер: {providerNames[provider]}</p>}
    </div>
  );
}
