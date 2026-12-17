import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  FileText,
  LoaderCircle,
  ShieldCheck,
  Sun,
  Moon,
  X,
} from "lucide-react";
import { stateName } from "./api";

export function navigate(path: string) {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
  window.scrollTo(0, 0);
  document.getElementById("workspace-main")?.focus();
}
export function Link({
  to,
  children,
  className = "",
  ...props
}: {
  to: string;
  children: ReactNode;
  className?: string;
  [key: string]: any;
}) {
  return (
    <a
      href={to}
      className={className}
      {...props}
      onClick={(e) => {
        if (!e.ctrlKey && !e.metaKey) {
          e.preventDefault();
          navigate(to);
        }
      }}
    >
      {children}
    </a>
  );
}
export function usePath() {
  const [path, setPath] = useState({
    pathname: location.pathname,
    search: location.search,
  });
  useEffect(() => {
    const listener = () =>
      setPath({ pathname: location.pathname, search: location.search });
    window.addEventListener("popstate", listener);
    return () => window.removeEventListener("popstate", listener);
  }, []);
  return path.pathname;
}
export function Brand() {
  return (
    <span className="brand">
      <span className="brand-icon">
        <FileText size={21} />
      </span>
      DocuMind <span className="brand-ai">AI</span>
    </span>
  );
}
export function ThemeButton() {
  const [dark, setDark] = useState(
    () => localStorage.getItem("documind-theme") === "dark",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("documind-theme", dark ? "dark" : "light");
  }, [dark]);
  return (
    <button
      className="icon-button"
      aria-label={dark ? "Use light theme" : "Use dark theme"}
      onClick={() => setDark(!dark)}
    >
      {dark ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
export function Badge({ state }: { state: string }) {
  return (
    <span className={"badge " + (state || "pending")}>{stateName(state)}</span>
  );
}
export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <FileText />
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  );
}
export function Loading() {
  return (
    <div
      aria-busy="true"
      aria-label="Loading saved information"
      className="skeleton-group"
    >
      <div className="skeleton" />
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  );
}
export function ErrorBox({ error }: { error: string }) {
  return error ? (
    <div className="alert error" role="alert">
      {error}
    </div>
  ) : null;
}
export function PageTitle({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <header className="page-title">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </header>
  );
}
export function Button({
  busy,
  children,
  ...props
}: {
  busy?: boolean;
  children: ReactNode;
  [key: string]: any;
}) {
  return (
    <button {...props} disabled={busy || props.disabled}>
      {busy && <LoaderCircle size={16} className="spin" />}
      {children}
    </button>
  );
}
export function Toast({
  message,
  close,
}: {
  message: string;
  close: () => void;
}) {
  useEffect(() => {
    if (message) {
      const t = setTimeout(close, 6000);
      return () => clearTimeout(t);
    }
  }, [message, close]);
  return message ? (
    <div className="toast" role="status">
      <Check size={18} />
      {message}
      <button
        className="icon-button"
        aria-label="Dismiss notification"
        onClick={close}
      >
        <X size={15} />
      </button>
    </div>
  ) : null;
}
export function Metric({
  label,
  value,
  hint,
}: {
  label: string;
  value: ReactNode;
  hint: string;
}) {
  return (
    <div className="card metric">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{hint}</small>
    </div>
  );
}
export function LocalNotice() {
  return (
    <span className="local-note">
      <ShieldCheck size={14} /> Local processing · Human verification
    </span>
  );
}
export function ArrowLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link className="text-link" to={to}>
      {children}
      <ArrowRight size={16} />
    </Link>
  );
}
