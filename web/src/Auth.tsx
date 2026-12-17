import { useState } from "react";
import { ArrowLeft, ArrowRight, KeyRound, ShieldCheck } from "lucide-react";
import { api, send, type User } from "./api";
import { Brand, Button, ErrorBox, Link, ThemeButton, navigate } from "./ui";

export default function Auth({
  path,
  onLogin,
}: {
  path: string;
  onLogin: (u: User) => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const signin = path === "/signin",
    signup = path === "/signup",
    forgot = path === "/forgot-password";
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const title = signin
    ? "Welcome back."
    : signup
      ? "Your workspace starts here."
      : forgot
        ? "Forgot your password?"
        : "Set a new password.";
  const subtitle = signin
    ? "Sign in to your document workspace."
    : signup
      ? "Access is by invitation. Ask your administrator for a private invitation link."
      : forgot
        ? "Request account recovery through your administrator."
        : "Use your private, single-use reset link.";
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    const f = new FormData(e.currentTarget);
    try {
      if (signin) {
        const r = await api(
          "/api/auth/login",
          send("POST", { email: f.get("email"), password: f.get("password") }),
        );
        onLogin(r.user);
        navigate("/app");
      } else if (signup) {
        await api(
          "/api/auth/register",
          send("POST", {
            name: f.get("name"),
            password: f.get("password"),
            token,
          }),
        );
        setMessage("Account created. You can now sign in.");
        history.replaceState({}, "", location.pathname);
      } else if (forgot) {
        const r = await api(
          "/api/auth/forgot-password",
          send("POST", { email: f.get("email") }),
        );
        setMessage(r.message);
      } else {
        await api(
          "/api/auth/reset-password",
          send("POST", { password: f.get("password"), token }),
        );
        setMessage(
          "Password reset. All previous sessions were revoked. Sign in with your new password.",
        );
        history.replaceState({}, "", location.pathname);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="auth-page">
      <div className="auth-nav">
        <Link to="/">
          <Brand />
        </Link>
        <ThemeButton />
      </div>
      <div className="auth-layout">
        <aside className="auth-story">
          <span className="eyebrow">A clearer document workflow</span>
          <h1>
            From information
            <br />
            to informed decisions.
          </h1>
          <p>
            Read locally. Inspect the evidence. Keep human judgment at the
            center.
          </p>
          <div className="auth-principles">
            <span>
              <ShieldCheck />
              Private workspaces
            </span>
            <span>
              <KeyRound />
              Invitation-based access
            </span>
          </div>
          <small>
            AI predictions require verification. No paid AI API is used.
          </small>
        </aside>
        <main className="auth-card card">
          <Link to="/" className="text-link">
            <ArrowLeft size={15} />
            Back to product
          </Link>
          <h2>{title}</h2>
          <p>{subtitle}</p>
          <ErrorBox error={error} />
          {message ? (
            <div className="alert success" role="status">
              {message}
              <p>
                <Link to="/signin">Go to sign in →</Link>
              </p>
            </div>
          ) : signup && !token ? (
            <div className="alert">
              <strong>An invitation is required.</strong>
              <p>
                Open the link sent privately by your administrator. Public
                registration is disabled.
              </p>
              <p>
                First workspace setup? Run{" "}
                <code>python -m scripts.init_admin</code> in the configured
                project environment.
              </p>
              <Link to="/signin" className="button secondary">
                I already have an account
              </Link>
            </div>
          ) : (
            <form onSubmit={submit}>
              {signup && (
                <label>
                  Full name
                  <input
                    name="name"
                    autoComplete="name"
                    required
                    maxLength={100}
                  />
                </label>
              )}
              {(signin || forgot) && (
                <label>
                  Email address
                  <input
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                    maxLength={254}
                  />
                </label>
              )}
              {!forgot && (
                <label>
                  Password
                  <input
                    name="password"
                    type="password"
                    autoComplete={signin ? "current-password" : "new-password"}
                    required
                    minLength={signin ? 1 : 12}
                    maxLength={128}
                  />
                  {!signin && (
                    <small>
                      Use at least 12 characters. Avoid reused passwords.
                    </small>
                  )}
                </label>
              )}
              {signin && (
                <Link to="/forgot-password" className="text-link">
                  Forgot password?
                </Link>
              )}
              <Button className="primary" busy={busy} type="submit">
                {signin
                  ? "Sign in"
                  : signup
                    ? "Create account"
                    : forgot
                      ? "Request reset"
                      : "Reset password"}
                <ArrowRight size={16} />
              </Button>
            </form>
          )}
          <div className="auth-footer">
            {signin ? (
              <span>
                New here? <Link to="/signup">Use an invitation</Link>
              </span>
            ) : (
              <Link to="/signin">Already have access? Sign in</Link>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
