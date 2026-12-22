import { AppState } from 'react-native';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  clearAuthSession,
  forgetLastEmail,
  getAccessToken,
  getAuthUser,
  loginRequest,
  refreshAuthSession,
  setLoginNotice,
  subscribeAuth,
  type AuthUser,
} from '../api/auth';
import { getApiBaseUrl } from '../api/config';
import { getDeviceId } from '../api/deviceId';
import { deleteAccount as deleteAccountRequest, type DeleteAccountResult } from '../api/client';

type AuthContextValue = {
  ready: boolean;
  user: AuthUser | null;
  token: string | null;
  signedIn: boolean;
  refresh: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  /** Delete the account on the server, then wipe the local session and upload queues. */
  deleteAccount: (password: string, doneNotice: string) => Promise<DeleteAccountResult>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [t, u] = await Promise.all([getAccessToken(), getAuthUser()]);
    setToken(t);
    setUser(u);
  }, []);

  useEffect(() => {
    refresh().finally(() => setReady(true));
    return subscribeAuth(() => {
      refresh();
    });
  }, [refresh]);

  // Keep the session alive: renew the token on launch and whenever the app comes back to the foreground.
  useEffect(() => {
    const renew = async () => {
      const [apiBase, deviceId] = await Promise.all([getApiBaseUrl(), getDeviceId()]);
      await refreshAuthSession(apiBase, deviceId);
    };
    renew().catch(() => {});
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') renew().catch(() => {});
    });
    return () => sub.remove();
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const apiBase = await getApiBaseUrl();
    const deviceId = await getDeviceId();
    const next = await loginRequest(apiBase, email, password, deviceId);
    const t = await getAccessToken();
    setUser(next);
    setToken(t);
    // Upload any CapAPS readings queued while signed out
    const { flushGlucosePending } = await import('../glucoseCloudSync');
    flushGlucosePending().catch(() => {});
  }, []);

  const signOut = useCallback(async () => {
    await clearAuthSession();
    setUser(null);
    setToken(null);
  }, []);

  const deleteAccount = useCallback(
    async (password: string, doneNotice: string): Promise<DeleteAccountResult> => {
      const result = await deleteAccountRequest(password);
      if (result !== 'deleted') return result;
      // Stop background uploads and drop anything queued for this account.
      const [glucose, pump, activity] = await Promise.all([
        import('../glucoseCloudSync'),
        import('../pumpCloudSync'),
        import('../activityCloudSync'),
      ]);
      glucose.stopGlucoseAutoSync();
      pump.stopPumpAutoSync();
      activity.stopActivityAutoSync();
      await Promise.all([
        glucose.clearGlucosePending().catch(() => {}),
        pump.clearPumpPending().catch(() => {}),
        forgetLastEmail().catch(() => {}),
      ]);
      setLoginNotice(doneNotice);
      await clearAuthSession();
      setUser(null);
      setToken(null);
      return result;
    },
    []
  );

  const value = useMemo(
    () => ({
      ready,
      user,
      token,
      signedIn: Boolean(token),
      refresh,
      signIn,
      signOut,
      deleteAccount,
    }),
    [ready, user, token, refresh, signIn, signOut, deleteAccount]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
