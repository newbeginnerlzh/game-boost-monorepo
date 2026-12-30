import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { fetchCurrentUser, type AuthTokenOut, type UserMeOut } from "../api/auth";
import { getAccessToken, setAccessToken, setUnauthorizedHandler } from "../api/client";
import { useToast } from "../components/ToastProvider";

interface AuthContextValue {
  user: UserMeOut | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  applyAuthSession: (session: AuthTokenOut) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const [hasToken, setHasToken] = useState<boolean>(() => Boolean(getAccessToken()));

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchCurrentUser,
    enabled: hasToken,
    retry: false,
  });

  const logout = useCallback(() => {
    setAccessToken(null);
    setHasToken(false);
    queryClient.setQueryData(["auth", "me"], null);
    void queryClient.invalidateQueries({ queryKey: ["task"] });
  }, [queryClient]);

  const applyAuthSession = useCallback(
    (session: AuthTokenOut) => {
      setAccessToken(session.access_token);
      setHasToken(true);
      queryClient.setQueryData(["auth", "me"], session.user);
      void queryClient.invalidateQueries({ queryKey: ["task"] });
    },
    [queryClient]
  );

  useEffect(() => {
    setUnauthorizedHandler((reason) => {
      setHasToken(false);
      queryClient.setQueryData(["auth", "me"], null);
      showToast(reason.message || "登录已失效，请重新登录", "error");
    });
    return () => setUnauthorizedHandler(null);
  }, [queryClient, showToast]);

  const user = hasToken ? (meQuery.data ?? null) : null;

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading: hasToken && meQuery.isPending,
        isAuthenticated: Boolean(user),
        applyAuthSession,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
