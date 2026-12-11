'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { demoLogin, fetchApiHealth, fetchMe, setMyPin } from './api';
import { useDemoStore } from './demo-store';
import { AuthPrincipal, UserRole } from './types';

const TOKEN_STORAGE_KEY = 'jp_auth_token';
const PRINCIPAL_STORAGE_KEY = 'jp_auth_principal';

const DEMO_EMAILS: Record<UserRole, string> = {
  owner: 'meena@jewellerspromise.demo',
  manager: 'kavya@jewellerspromise.demo',
  staff: 'arjun@jewellerspromise.demo',
  karigar: 'murugan@jewellerspromise.demo',
  auditor: 'auditor@jewellerspromise.demo',
  customer: 'anita@jewellerspromise.demo',
};

interface AuthContextValue {
  token: string | null;
  principal: AuthPrincipal | null;
  role: UserRole;
  apiOnline: boolean;
  demoMode: boolean;
  isAuthenticating: boolean;
  authError: string | null;
  loginAsRole: (role: UserRole, email?: string) => Promise<void>;
  setPin: (pin: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const { role: demoRole, setRole: setDemoRole } = useDemoStore();
  const [token, setToken] = useState<string | null>(null);
  const [principal, setPrincipal] = useState<AuthPrincipal | null>(null);
  const [apiOnline, setApiOnline] = useState(false);
  const [demoMode, setDemoMode] = useState(true);
  const [isAuthenticating, setIsAuthenticating] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const persistSession = useCallback(
    (nextToken: string | null, nextPrincipal: AuthPrincipal | null) => {
      setToken(nextToken);
      setPrincipal(nextPrincipal);
      if (typeof window !== 'undefined') {
        if (nextToken && nextPrincipal) {
          window.sessionStorage.setItem(TOKEN_STORAGE_KEY, nextToken);
          window.sessionStorage.setItem(PRINCIPAL_STORAGE_KEY, JSON.stringify(nextPrincipal));
        } else {
          window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
          window.sessionStorage.removeItem(PRINCIPAL_STORAGE_KEY);
        }
      }
      if (nextPrincipal) {
        setDemoRole(nextPrincipal.role);
      }
    },
    [setDemoRole]
  );

  const loginAsRole = useCallback(
    async (targetRole: UserRole, customEmail?: string) => {
      setIsAuthenticating(true);
      setAuthError(null);
      setDemoRole(targetRole);
      try {
        const email = customEmail || DEMO_EMAILS[targetRole];
        const res = await demoLogin(email, targetRole);
        persistSession(res.access_token, res.principal);
        setApiOnline(true);
        await queryClient.invalidateQueries();
      } catch (err) {
        setAuthError(err instanceof Error ? err.message : 'Authentication failed');
      } finally {
        setIsAuthenticating(false);
      }
    },
    [persistSession, queryClient, setDemoRole]
  );

  const setPin = useCallback(
    async (pin: string) => {
      if (!token) throw new Error('Authenticate with the backend before setting a PIN.');
      await setMyPin(token, pin);
    },
    [token]
  );

  const logout = useCallback(() => {
    persistSession(null, null);
    queryClient.clear();
  }, [persistSession, queryClient]);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      setIsAuthenticating(true);
      try {
        const health = await fetchApiHealth();
        if (cancelled) return;
        setApiOnline(health.status === 'ok');
        setDemoMode(Boolean(health.demo_mode ?? true));

        const savedToken =
          typeof window !== 'undefined' ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY) : null;
        if (savedToken) {
          try {
            const me = await fetchMe(savedToken);
            if (!cancelled) {
              persistSession(savedToken, me);
              setIsAuthenticating(false);
              return;
            }
          } catch {
            // Token invalid/expired; fall through to demo login if enabled
          }
        }

        if (health.demo_mode) {
          const res = await demoLogin(DEMO_EMAILS[demoRole] || DEMO_EMAILS.owner, demoRole);
          if (!cancelled) {
            persistSession(res.access_token, res.principal);
          }
        }
      } catch {
        if (!cancelled) {
          setApiOnline(false);
        }
      } finally {
        if (!cancelled) {
          setIsAuthenticating(false);
        }
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
    // Run once on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <AuthContext.Provider
      value={{
        token,
        principal,
        role: principal?.role || demoRole,
        apiOnline,
        demoMode,
        isAuthenticating,
        authError,
        loginAsRole,
        setPin,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
