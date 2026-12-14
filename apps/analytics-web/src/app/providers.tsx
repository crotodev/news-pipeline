import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiClient, type Identity } from "../lib/api";
type LoginBody = Parameters<ApiClient["login"]>[0];
type Session = {
  api: ApiClient;
  identity: Identity | null;
  loading: boolean;
  expired: boolean;
  error: string | null;
  reload: (background?: boolean) => Promise<boolean>;
  signIn: (body: LoginBody) => Promise<void>;
  signedOut: () => void;
};
const SessionContext = createContext<Session | null>(null);
export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("AppProviders is required");
  return value;
}
export function AppProviders({
  children,
  client,
}: {
  children: ReactNode;
  client?: ApiClient;
}) {
  const [api] = useState(() => client || new ApiClient());
  const [queries] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: false,
            refetchOnWindowFocus: false,
            staleTime: 30000,
          },
        },
      }),
  );
  const [identity, setIdentity] = useState<Identity | null>(null),
    [loading, setLoading] = useState(true),
    [expired, setExpired] = useState(false),
    [error, setError] = useState<string | null>(null);
  const generation = useRef(0),
    identityRequest = useRef<AbortController | null>(null);
  function clear() {
    generation.current++;
    identityRequest.current?.abort();
    api.setCsrf(null);
    setIdentity(null);
    void queries.cancelQueries();
    queries.clear();
  }
  api.onExpired = () => {
    setExpired(identity !== null);
    clear();
    setLoading(false);
  };
  async function reload(background = false) {
    identityRequest.current?.abort();
    const abort = new AbortController();
    identityRequest.current = abort;
    const current = ++generation.current;
    if (!background) setLoading(true);
    setError(null);
    try {
      const me = await api.me(abort.signal);
      if (current === generation.current) {
        api.setCsrf(me.csrf_token);
        setIdentity(me);
        setExpired(false);
        return true;
      }
    } catch (reason) {
      if (!abort.signal.aborted && current === generation.current) {
        setIdentity(null);
        setError(
          reason instanceof Error ? reason.message : "Identity is unavailable.",
        );
      }
    } finally {
      if (!abort.signal.aborted && current === generation.current)
        setLoading(false);
    }
    return false;
  }
  async function signIn(body: LoginBody) {
    identityRequest.current?.abort();
    generation.current++;
    await api.login(body);
    if (!(await reload()))
      throw new Error("Unable to confirm your session. Try signing in again.");
  }
  useEffect(() => {
    void reload();
    return () => {
      identityRequest.current?.abort();
      generation.current++;
    };
  }, [api]);
  return (
    <QueryClientProvider client={queries}>
      <SessionContext.Provider
        value={{
          api,
          identity,
          loading,
          expired,
          error,
          reload,
          signIn,
          signedOut: () => {
            clear();
            setExpired(false);
            setError(null);
          },
        }}
      >
        {children}
      </SessionContext.Provider>
    </QueryClientProvider>
  );
}
