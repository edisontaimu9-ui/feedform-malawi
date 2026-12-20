import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, setAuthEventHandler } from "../api/client";
import { authApi } from "../api/endpoints";
import type { AuthUser, Role } from "../types/api";
import { hasRole } from "./roles";

export type AuthStatus = "loading" | "signed_out" | "signed_in" | "unavailable";

export interface AuthValue {
  status: AuthStatus;
  user: AuthUser | null;
  /** Why the sign-in page is showing, e.g. the session ended while the person was working. */
  notice: string | null;
  /** The reason the server could not be asked who is signed in (status "unavailable"). */
  error: ApiError | null;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  changePassword: (current: string, next: string) => Promise<void>;
  retry: () => void;
  /** True when the signed-in person has at least this role. Nobody signed in can do nothing. */
  can: (minimum: Role) => boolean;
}

/** Without a provider nobody is signed in, so a forgotten provider can never open anything. */
const SIGNED_OUT: AuthValue = {
  status: "signed_out",
  user: null,
  notice: null,
  error: null,
  signIn: async () => undefined,
  signOut: async () => undefined,
  changePassword: async () => undefined,
  retry: () => undefined,
  can: () => false,
};

export const AuthContext = createContext<AuthValue>(SIGNED_OUT);

export function useAuth(): AuthValue {
  return useContext(AuthContext);
}

/** Shorthand for "may this person change data?" (the nutritionist role or higher). */
export function useCanChange(): boolean {
  return useAuth().can("nutritionist");
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [attempt, setAttempt] = useState(0);

  const signedIn = useCallback((person: AuthUser) => {
    setUser(person);
    setStatus("signed_in");
    setNotice(null);
    setError(null);
  }, []);

  const signedOut = useCallback((why: string | null) => {
    setUser(null);
    setStatus("signed_out");
    setNotice(why);
    setError(null);
  }, []);

  const refresh = useCallback(async () => {
    try {
      signedIn(await authApi.me());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        signedOut(null);
      } else {
        setUser(null);
        setStatus("unavailable");
        setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
      }
    }
  }, [signedIn, signedOut]);

  useEffect(() => {
    void refresh();
  }, [refresh, attempt]);

  // Any call that fails because the session has ended, or because the password must be changed,
  // is reported by the client; the screen follows.
  useEffect(() => {
    setAuthEventHandler((event) => {
      if (event === "session_ended") signedOut("Your session has ended. Sign in again to continue.");
      else void refresh();
    });
    return () => setAuthEventHandler(null);
  }, [refresh, signedOut]);

  const signIn = useCallback(
    async (username: string, password: string) => {
      signedIn(await authApi.login(username, password));
    },
    [signedIn],
  );

  const signOut = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // Nothing more to do: the person asked to leave, so the screen leaves either way.
    }
    signedOut(null);
  }, [signedOut]);

  const changePassword = useCallback(
    async (current: string, next: string) => {
      await authApi.changePassword(current, next);
      await refresh();
    },
    [refresh],
  );

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      notice,
      error,
      signIn,
      signOut,
      changePassword,
      retry: () => {
        setStatus("loading");
        setAttempt((n) => n + 1);
      },
      can: (minimum) => status === "signed_in" && hasRole(user?.role, minimum),
    }),
    [status, user, notice, error, signIn, signOut, changePassword],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
