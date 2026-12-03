import { useRef, useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../../app/providers";
import { ApiProblem } from "../../lib/api";
export function LoginPage() {
  const { api, identity, signIn, expired, error: sessionError } = useSession(),
    navigate = useNavigate(),
    location = useLocation();
  const [bootstrap, setBootstrap] = useState(false),
    [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const newPassword = useRef<HTMLInputElement>(null);
  const target = location.state?.returnTo;
  const destination =
    typeof target === "string" &&
    target.startsWith("/") &&
    !target.startsWith("//") &&
    !target.startsWith("/login")
      ? target
      : "/overview";
  if (identity) return <Navigate to={destination} replace />;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setPending(true);
    setError("");
    try {
      await signIn({
        email: String(data.get("email")),
        password: String(data.get("password")),
        ...(bootstrap
          ? { new_password: String(data.get("new_password")) }
          : {}),
      });
      form.reset();
      navigate(destination, { replace: true });
    } catch (reason) {
      if (
        reason instanceof ApiProblem &&
        reason.problem.type?.endsWith("bootstrap_password_required")
      ) {
        setBootstrap(true);
        setError(
          "First sign-in requires a new password. Keep your bootstrap secret in the password field.",
        );
        requestAnimationFrame(() => newPassword.current?.focus());
      } else
        setError(reason instanceof Error ? reason.message : "Sign in failed.");
    } finally {
      setPending(false);
    }
  }
  return (
    <main className="login-page">
      <aside className="login-story">
        <a className="brand" href="/">
          <span className="brand-mark">N/</span> NEWSROOM
        </a>
        <div>
          <p className="eyebrow">PIPELINE INTELLIGENCE / 01</p>
          <h2>
            Clarity at every
            <br />
            stage.
          </h2>
          <p>
            A shared workspace for the people
            <br />
            behind the news pipeline.
          </p>
        </div>
        <p className="mono">INGEST → UNDERSTAND → OBSERVE</p>
      </aside>
      <section className="login-form">
        <p className="eyebrow">SECURE WORKSPACE</p>
        <h1>Sign in to your workspace</h1>
        {api.signInMode === "local" ? (
          <p>Use your local account to continue.</p>
        ) : (
          <a className="primary" href="/api/v1/auth/oidc/start">
            Sign in with your identity provider
          </a>
        )}
        {api.signInMode === "oidc-emergency" && (
          <p>Emergency administrator sign-in</p>
        )}
        {expired && <p role="status">Your session expired. Sign in again.</p>}
        {sessionError && !expired && <p role="alert">{sessionError}</p>}
        {api.signInMode !== "oidc" && (
          <form onSubmit={submit} aria-busy={pending}>
            <label>
              Email address
              <input
                name="email"
                type="email"
                autoComplete="username"
                required
                maxLength={320}
              />
            </label>
            <label>
              {bootstrap ? "Bootstrap secret" : "Password"}
              <input
                name="password"
                type="password"
                autoComplete="current-password"
                required
                maxLength={256}
              />
            </label>
            {bootstrap && (
              <label>
                New password
                <input
                  ref={newPassword}
                  name="new_password"
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={256}
                  required
                />
                <small>
                  12–256 characters, different from the bootstrap secret.
                </small>
              </label>
            )}
            {api.signInMode === "local" && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={bootstrap}
                  onChange={(e) => setBootstrap(e.target.checked)}
                />
                First administrator sign-in
              </label>
            )}
            {error && (
              <p role="alert" className="form-error">
                {error}
              </p>
            )}
            <button className="primary" disabled={pending}>
              {pending
                ? "Signing in…"
                : bootstrap
                  ? "Set password & sign in"
                  : "Sign in"}{" "}
              <span aria-hidden="true">↗</span>
            </button>
          </form>
        )}
        {api.signInMode === "local" && (
          <p className="login-note">
            First administrator? Use the secret issued by the local bootstrap
            command and choose a new password.
          </p>
        )}
      </section>
    </main>
  );
}
