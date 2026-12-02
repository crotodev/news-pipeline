import { useState } from "react";
import { ApiProblem } from "../../lib/api";
import {
  Panel,
  RequestState,
  Result,
  ReasonInput,
  usePaged,
  useWrite,
  type S,
} from "../operations/ConsoleShared";
const roles = ["viewer", "analyst", "operator", "admin"] as const;
export function UserSettings() {
  const list = usePaged<S["UserList"]>("/settings/users"),
    action = useWrite(),
    [target, setTarget] = useState<S["UserSetting"] | null>(null);
  const conflict =
    action.error instanceof ApiProblem &&
    action.error.problem.type ===
      "urn:news-analytics:problem:settings_conflict";
  async function reloadAccount() {
    const result = await list.query.refetch();
    if (result.isError) return;
    setTarget(
      result.data?.items.find((account) => account.id === target?.id) ?? null,
    );
    action.reset();
  }
  return (
    <>
      <Panel title="User accounts">
        <RequestState query={list.query} />
        {list.query.data && (
          <>
            {list.query.data.items.map((u) => (
              <div className="console-row" key={u.id}>
                <strong>{u.email}</strong>
                <span>
                  {u.role} ·{" "}
                  {u.disabled
                    ? "Disabled"
                    : u.bootstrap_pending
                      ? "Initial password change required"
                      : "Active"}
                </span>
                <button
                  onClick={() => {
                    action.reset();
                    setTarget(u);
                  }}
                >
                  Edit {u.email}
                </button>
              </div>
            ))}
            {list.controls}
          </>
        )}
        {target && (
          <form
            key={JSON.stringify([target.id, target.role, target.disabled])}
            onSubmit={(event) => {
              event.preventDefault();
              const d = new FormData(event.currentTarget);
              action.mutate(
                {
                  path: "/settings/users/" + encodeURIComponent(target.id),
                  method: "PATCH",
                  body: {
                    observed: { role: target.role, disabled: target.disabled },
                    role: d.get("role"),
                    disabled: d.has("disabled"),
                    reason: d.get("reason"),
                  },
                },
                { onSuccess: () => setTarget(null) },
              );
            }}
          >
            <h3>Edit {target.email}</h3>
            <label>
              Account role
              <select name="role" defaultValue={target.role}>
                {roles.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
            <label>
              <input
                type="checkbox"
                name="disabled"
                defaultChecked={target.disabled}
              />
              Disable account
            </label>
            <ReasonInput />
            <button disabled={action.isPending || conflict}>
              Save account
            </button>
            {conflict && (
              <button
                type="button"
                disabled={list.query.isFetching}
                onClick={() => void reloadAccount()}
              >
                Reload account
              </button>
            )}
            <button type="button" onClick={() => setTarget(null)}>
              Cancel edit
            </button>
          </form>
        )}
        <Result action={action} />
      </Panel>
      <Panel title="Create local account">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget,
              d = new FormData(form);
            action.mutate(
              {
                path: "/settings/users",
                body: {
                  email: d.get("email"),
                  role: d.get("role"),
                  initial_password: d.get("password"),
                  reason: d.get("reason"),
                },
              },
              { onSuccess: () => form.reset() },
            );
          }}
        >
          <label>
            Email address
            <input name="email" type="email" maxLength={320} required />
          </label>
          <label>
            Initial password
            <input
              name="password"
              type="password"
              minLength={12}
              maxLength={256}
              autoComplete="new-password"
              required
            />
          </label>
          <p>The user must replace this password at first sign-in.</p>
          <label>
            New account role
            <select name="role">
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <ReasonInput />
          <button disabled={action.isPending}>Create account</button>
        </form>
      </Panel>
    </>
  );
}
