import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { UserManager, WebStorageStateStore } from "oidc-client-ts";
import type { User } from "oidc-client-ts";
import { setAccessTokenProvider } from "../api/client";

const authority = import.meta.env.VITE_OIDC_AUTHORITY || "http://localhost:8081/realms/quickship";
const clientId = import.meta.env.VITE_OIDC_CLIENT_ID || "quickship-ui";
const scope = import.meta.env.VITE_OIDC_SCOPE || "openid";

export const oidcUserManager = new UserManager({
  authority,
  client_id: clientId,
  redirect_uri: `${window.location.origin}/auth/callback`,
  post_logout_redirect_uri: window.location.origin,
  response_type: "code",
  scope,
  userStore: new WebStorageStateStore({ store: window.sessionStorage }),
  automaticSilentRenew: true,
  monitorSession: false,
});

let signinCallbackPromise: Promise<User | undefined> | undefined;

export interface AuthContextValue {
  isLoading: boolean;
  user: User | null;
  error: string | null;
  signIn: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loaded = (nextUser: User) => {
      if (active) setUser(nextUser);
    };
    const unloaded = () => {
      if (active) setUser(null);
    };
    oidcUserManager.events.addUserLoaded(loaded);
    oidcUserManager.events.addUserUnloaded(unloaded);

    void (async () => {
      try {
        const callback = window.location.pathname === "/auth/callback";
        if (callback) {
          signinCallbackPromise ??= oidcUserManager.signinCallback();
          const callbackUser = await signinCallbackPromise;
          const state = callbackUser?.state as { returnTo?: string } | undefined;
          const returnTo =
            state?.returnTo?.startsWith("/") && !state.returnTo.startsWith("//")
              ? state.returnTo
              : "/";
          window.location.replace(returnTo);
          return;
        }
        const currentUser = await oidcUserManager.getUser();
        if (active) setUser(currentUser && !currentUser.expired ? currentUser : null);
      } catch {
        if (active) setError("Sign-in could not be completed. Try again.");
      } finally {
        if (active) setIsLoading(false);
      }
    })();

    return () => {
      active = false;
      oidcUserManager.events.removeUserLoaded(loaded);
      oidcUserManager.events.removeUserUnloaded(unloaded);
    };
  }, []);

  useEffect(() => {
    setAccessTokenProvider(() => (user && !user.expired ? user.access_token : undefined));
    return () => setAccessTokenProvider(() => undefined);
  }, [user]);

  const value = useMemo<AuthContextValue>(
    () => ({
      isLoading,
      user,
      error,
      signIn: async () => {
        setError(null);
        signinCallbackPromise = undefined;
        const returnTo = `${window.location.pathname}${window.location.search}`;
        await oidcUserManager.signinRedirect({ state: { returnTo } });
      },
      signOut: async () => {
        await oidcUserManager.signoutRedirect();
      },
    }),
    [error, isLoading, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be called under AuthProvider");
  return value;
}
