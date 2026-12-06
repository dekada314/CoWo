import { FormEvent, useEffect, useState } from "react";
import { AlertCircle, Check, Eye, EyeOff, LoaderCircle, X } from "lucide-react";
import { api, humanizeError } from "../lib/api";
import { AuthNeuralScene } from "./AuthNeuralScene";
import "../auth.css";

type Props = {
  onAuthenticated: () => Promise<void>;
};

export function AuthScreen({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  useEffect(() => {
    if (!error) return;
    const timer = window.setTimeout(() => setError(""), 6000);
    return () => window.clearTimeout(timer);
  }, [error]);

  function emailPolicyError(value: string): string | null {
    const normalized = value.trim();
    if (!normalized) return "Введите email";
    if (normalized.length > 64) return "Email слишком длинный (максимум 64 символа)";
    if (!/^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$/.test(normalized)) {
      return "Введите корректный email";
    }
    return null;
  }

  function passwordPolicyError(value: string): string | null {
    if (value.length < 8) return "Пароль должен содержать минимум 8 символов";
    if (![...value].some((character) => character.toUpperCase() === character && character.toLowerCase() !== character)) {
      return "Добавьте хотя бы одну заглавную букву";
    }
    if (![...value].some((character) => character.toLowerCase() === character && character.toUpperCase() !== character)) {
      return "Добавьте хотя бы одну строчную букву";
    }
    return null;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const emailError = emailPolicyError(email);
    if (emailError) {
      setError(emailError);
      return;
    }
    if (mode === "register") {
      const policyError = passwordPolicyError(password);
      if (policyError) {
        setError(policyError);
        return;
      }
    }
    setLoading(true);
    setError("");
    try {
      if (mode === "register") {
        await api.register(email, password);
      }
      await api.login(email, password);
      await onAuthenticated();
    } catch (requestError) {
      setError(humanizeError(requestError));
    } finally {
      setLoading(false);
    }
  }

  function changeMode(nextMode: "login" | "register") {
    setMode(nextMode);
    setError("");
  }

  return (
    <main className="auth-layout neural-auth">
      <AuthNeuralScene />
      <div className="auth-wordmark">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 4 3.5 19h17L12 4Z" stroke="#8797a7" strokeWidth="1.2" /><circle cx="12" cy="4" r="3.2" fill="#abcbe8" /><circle cx="3.5" cy="19" r="2.7" fill="#dce0e5" /><circle cx="20.5" cy="19" r="2.7" fill="#dce0e5" /></svg>
        <span>CoWO</span>
      </div>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-heading">
            <h2>{mode === "login" ? "Добро пожаловать" : "Создайте аккаунт"}</h2>
            <p>
              {mode === "login"
                ? "Войдите, чтобы продолжить работу с корпусом."
                : "Пара минут — и можно загружать первые документы."}
            </p>
          </div>

          <div className="auth-switch" role="group" aria-label="Режим авторизации">
            <button
              type="button"
              className={mode === "login" ? "is-active" : ""}
              aria-pressed={mode === "login"}
              disabled={loading}
              onClick={() => changeMode("login")}
            >
              Вход
            </button>
            <button
              type="button"
              className={mode === "register" ? "is-active" : ""}
              aria-pressed={mode === "register"}
              disabled={loading}
              onClick={() => changeMode("register")}
            >
              Регистрация
            </button>
          </div>

          <form onSubmit={submit} className="auth-form" noValidate>
            <label>
              <span>Email</span>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.ru"
                autoComplete="email"
                aria-invalid={Boolean(error) && Boolean(emailPolicyError(email))}
                required
              />
            </label>
            <label>
              <span>Пароль</span>
              <div className="auth-password-field"><input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => {
                  setPassword(event.target.value);
                  if (mode === "register" && !passwordPolicyError(event.target.value)) {
                    setError("");
                  }
                }}
                placeholder="Не менее 8 символов"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                aria-invalid={mode === "register" && Boolean(error)}
                required
              />
              <button type="button" className="auth-password-toggle" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"} aria-pressed={showPassword}>
                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
              </button></div>
            </label>
            <div className="auth-password-meter" aria-hidden="true">{[password.length >= 8, /\p{Lu}/u.test(password), /\p{Ll}/u.test(password), password.length >= 12].map((met, index) => <i key={index} className={met ? "is-met" : ""} />)}</div>
            {mode === "register" && (
              <div className="password-note">
                <Check size={15} /> Минимум 8 символов, заглавная и строчная буквы
              </div>
            )}
            <button className="button button--primary button--wide" disabled={loading}>
              {loading && <LoaderCircle size={18} className="spin" />}
              {mode === "login" ? "Войти" : "Создать аккаунт"}
            </button>
          </form>
          <p className="auth-mode-footer">{mode === "login" ? "Нет аккаунта? " : "Уже есть аккаунт? "}<button type="button" disabled={loading} onClick={() => changeMode(mode === "login" ? "register" : "login")}>{mode === "login" ? "Зарегистрироваться" : "Войти"}</button></p>
        </div>
      </section>
      {error && (
        <div className="auth-toast" role="alert" aria-live="assertive">
          <AlertCircle size={20} />
          <span>{error}</span>
          <button type="button" onClick={() => setError("")} aria-label="Закрыть">
            <X size={17} />
          </button>
        </div>
      )}
    </main>
  );
}
