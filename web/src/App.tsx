import { useEffect, useState } from "react";
import {
  Bell,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  FileText,
  LayoutDashboard,
  Layers,
  Upload,
  FolderOpen,
  Workflow,
  ChartNoAxesCombined,
  History,
  Settings as SettingsIcon,
  Users,
  Activity as ActivityIcon,
  ShieldCheck,
  LogOut,
  Search,
  Menu,
  X,
} from "lucide-react";
import { api, securityToken, send, type User } from "./api";
import {
  Brand,
  Link,
  Loading,
  LocalNotice,
  ThemeButton,
  Toast,
  navigate,
  usePath,
} from "./ui";
import Landing from "./Landing";
import Auth from "./Auth";
import {
  Activity,
  Automation,
  Dashboard,
  Monitoring,
  Process,
  Services,
  Settings,
  UserManagement,
  useResource,
} from "./Workspace";
import { Documents, DocumentDetails } from "./Documents";

const navigation = [
  ["/app", "Overview", LayoutDashboard],
  ["/app/services", "Services", Layers],
  ["/app/process", "Process document", Upload],
  ["/app/documents", "My documents", FolderOpen],
  ["/app/automation", "Automation", Workflow],
  ["/app/analytics", "Analytics", ChartNoAxesCombined],
  ["/app/activity", "Activity history", History],
  ["/app/settings", "Settings", SettingsIcon],
] as const;
const administration = [
  ["/app/admin/users", "User management", Users],
  ["/app/admin/system", "System monitoring", ActivityIcon],
  ["/app/admin/audit", "Audit logs", ShieldCheck],
] as const;

export default function App() {
  const path = usePath();
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [toast, setToast] = useState("");
  useEffect(() => {
    let active = true;
    securityToken()
      .then(() => api("/api/auth/me"))
      .then((r) => {
        if (active) setUser(r.user);
      })
      .catch(() => {
        if (active) setUser(null);
      });
    const expired = () => {
      setUser(null);
      setToast("Your session ended. Sign in again.");
      navigate("/signin");
    };
    window.addEventListener("session-expired", expired);
    return () => {
      active = false;
      window.removeEventListener("session-expired", expired);
    };
  }, []);
  useEffect(() => {
    document.title = path.startsWith("/app")
      ? "Workspace · DocuMind AI"
      : "DocuMind AI · Document intelligence";
    if (user === null && path.startsWith("/app")) navigate("/signin");
  }, [path, user]);
  if (path === "/") return <Landing />;
  if (
    ["/signin", "/signup", "/forgot-password", "/reset-password"].includes(path)
  )
    return <Auth key={path} path={path} onLogin={setUser} />;
  if (!path.startsWith("/app"))
    return (
      <main className="not-found">
        <Brand />
        <h1>Page not found</h1>
        <p>This address does not match an application page.</p>
        <Link to="/" className="button primary">
          Return home
        </Link>
      </main>
    );
  if (!user)
    return (
      <div className="initial-loading">
        <Brand />
        <Loading />
      </div>
    );
  return (
    <>
      <Shell
        user={user}
        path={path}
        onLogout={async () => {
          try {
            await api("/api/auth/logout", send("POST"));
            setUser(null);
            navigate("/signin");
          } catch (e) {
            setToast((e as Error).message);
          }
        }}
      >
        {path === "/app" ? (
          <Dashboard />
        ) : path === "/app/services" ? (
          <Services />
        ) : path === "/app/process" ? (
          <Process toast={setToast} />
        ) : path === "/app/documents" ? (
          <Documents key={location.search} />
        ) : path.startsWith("/app/documents/") ? (
          <DocumentDetails
            key={path}
            id={path.split("/")[3]}
            toast={setToast}
          />
        ) : path === "/app/automation" ? (
          <Automation toast={setToast} />
        ) : path === "/app/analytics" ? (
          <Dashboard analytics />
        ) : path === "/app/activity" ? (
          <Activity />
        ) : path === "/app/settings" ? (
          <Settings user={user} onUser={setUser} toast={setToast} />
        ) : path.startsWith("/app/admin/") && user.role !== "admin" ? (
          <div className="alert error">Administrator access is required.</div>
        ) : path === "/app/admin/users" ? (
          <UserManagement toast={setToast} />
        ) : path === "/app/admin/system" ? (
          <Monitoring />
        ) : path === "/app/admin/audit" ? (
          <Activity admin />
        ) : (
          <div className="card">
            <h2>Page not found</h2>
            <Link to="/app">Return to overview</Link>
          </div>
        )}
      </Shell>
      <Toast message={toast} close={() => setToast("")} />
    </>
  );
}

function Shell({
  user,
  path,
  children,
  onLogout,
}: {
  user: User;
  path: string;
  children: React.ReactNode;
  onLogout: () => void;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [narrow, setNarrow] = useState(
    () => window.matchMedia("(max-width: 850px)").matches,
  );
  useEffect(() => {
    const query = window.matchMedia("(max-width: 850px)");
    const update = () => setNarrow(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const [notifications, setNotifications] = useState(false);
  const [q, setQ] = useState("");
  const alerts = useResource("/api/platform/notifications");
  const selected =
    [...navigation, ...administration].find(([url]) => url === path)?.[1] ||
    (path.startsWith("/app/documents/") ? "Document details" : "Workspace");
  useEffect(() => {
    setMobile(false);
    setNotifications(false);
  }, [path]);
  return (
    <div
      className={
        "app-shell " +
        (collapsed ? "collapsed" : "") +
        (mobile ? " mobile-open" : "")
      }
    >
      <a href="#workspace-main" className="skip-link">
        Skip to content
      </a>
      <aside
        className="sidebar"
        inert={narrow && !mobile}
        aria-hidden={narrow && !mobile}
      >
        <div className="sidebar-brand">
          <Link to="/app">
            <Brand />
          </Link>
          <button
            aria-label="Close mobile navigation"
            className="icon-button mobile-only"
            onClick={() => setMobile(false)}
          >
            <X size={19} />
          </button>
        </div>
        <span className="workspace-label">DOCUMENT WORKSPACE</span>
        <nav aria-label="Workspace navigation">
          {navigation.map(([url, label, Icon]) => (
            <Link
              key={url}
              to={url}
              title={collapsed ? label : undefined}
              className={
                path === url ||
                (url === "/app/documents" && path.startsWith(url + "/"))
                  ? "active"
                  : ""
              }
              aria-current={path === url ? "page" : undefined}
            >
              <Icon size={19} />
              <span>{label}</span>
            </Link>
          ))}
          {user.role === "admin" && (
            <>
              <span className="workspace-label admin-label">
                ADMINISTRATION
              </span>
              {administration.map(([url, label, Icon]) => (
                <Link
                  key={url}
                  to={url}
                  title={collapsed ? label : undefined}
                  className={path === url ? "active" : ""}
                >
                  <Icon size={19} />
                  <span>{label}</span>
                </Link>
              ))}
            </>
          )}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-card">
            <ShieldCheck size={18} />
            <div>
              <strong>Local intelligence</strong>
              <small>Review before approval</small>
            </div>
          </div>
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronsRight size={18} />
            ) : (
              <ChevronsLeft size={18} />
            )}
            <span>Collapse sidebar</span>
          </button>
        </div>
      </aside>
      {mobile && (
        <button
          className="sidebar-overlay"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <div className="workspace-content">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="icon-button mobile-only"
              onClick={() => setMobile(true)}
              aria-label="Open navigation"
            >
              <Menu size={20} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{selected}</strong>
          </div>
          <div className="topbar-tools">
            <form
              className="top-search"
              onSubmit={(e) => {
                e.preventDefault();
                navigate("/app/documents?q=" + encodeURIComponent(q));
              }}
            >
              <Search size={16} />
              <input
                aria-label="Search your documents"
                placeholder="Search documents…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </form>
            <ThemeButton />
            <div className="notification-wrap">
              <button
                className="icon-button"
                aria-label="Open processing notifications"
                aria-expanded={notifications}
                onClick={() => {
                  setNotifications(!notifications);
                  alerts.reload();
                }}
              >
                <Bell size={18} />
                {!!alerts.data?.items?.length && (
                  <span className="notification-dot" />
                )}
              </button>
              {notifications && (
                <section className="notification-popover card">
                  <h3>Processing notifications</h3>
                  {alerts.error ? (
                    <p>{alerts.error}</p>
                  ) : !alerts.data ? (
                    <Loading />
                  ) : !alerts.data.items.length ? (
                    <p>No completed or failed jobs yet.</p>
                  ) : (
                    alerts.data.items.map((n: any) => (
                      <Link key={n.id} to={"/app/documents/" + n.document_id}>
                        <FileText size={17} />
                        <span>
                          <strong>{n.filename}</strong>
                          <small>{n.status.replaceAll("_", " ")}</small>
                        </span>
                      </Link>
                    ))
                  )}
                </section>
              )}
            </div>
            <details className="profile-menu">
              <summary>
                <span className="avatar">
                  {user.name.trim().slice(0, 2).toUpperCase()}
                </span>
                <span className="profile-name">{user.name}</span>
              </summary>
              <div className="card profile-dropdown">
                <strong>{user.name}</strong>
                <small>{user.email}</small>
                <Link to="/app/settings">
                  <SettingsIcon size={16} />
                  Profile & sessions
                </Link>
                <button onClick={onLogout}>
                  <LogOut size={16} />
                  Sign out
                </button>
              </div>
            </details>
          </div>
        </header>
        <main id="workspace-main" tabIndex={-1}>
          {children}
        </main>
        <div className="workspace-footer">
          <LocalNotice />
          <span>Predictions are estimates, not guarantees.</span>
        </div>
      </div>
    </div>
  );
}
