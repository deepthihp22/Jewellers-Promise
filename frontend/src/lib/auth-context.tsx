'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError, fetchMe, loginShopApi, logoutShopApi, registerShopApi, setMyPin } from './api';
import { AuthPrincipal, UserRole } from './types';

const TOKEN_STORAGE_KEY = 'jp_auth_token';
const PRINCIPAL_STORAGE_KEY = 'jp_auth_principal';

interface RegisterShopPayload {
  shop_name: string;
  owner_name: string;
  mobile_number: string;
  password: string;
  city: string;
  state: string;
  email?: string;
  gstin?: string;
}

interface AuthContextValue {
  token: string | null;
  principal: AuthPrincipal | null;
  role: UserRole;
  isAuthenticated: boolean;
  isAuthenticating: boolean;
  authError: string | null;
  login: (identifier: string, password: string) => Promise<void>;
  register: (payload: RegisterShopPayload) => Promise<{ shop_code?: string }>;
  setPin: (pin: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(null);
  const [principal, setPrincipal] = useState<AuthPrincipal | null>(null);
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
    },
    []
  );

  const login = useCallback(
    async (identifier: string, password: string) => {
      setIsAuthenticating(true);
      setAuthError(null);
      try {
        const res = await loginShopApi(identifier, password);
        persistSession(res.access_token, {
          ...res.principal,
          shop_code: res.shop_code || res.principal.shop_code,
          store_name: res.store_name || res.principal.store_name,
        });
        await queryClient.invalidateQueries();
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Sign-in failed.';
        setAuthError(msg);
        throw err;
      } finally {
        setIsAuthenticating(false);
      }
    },
    [persistSession, queryClient]
  );

  const register = useCallback(
    async (payload: RegisterShopPayload) => {
      setIsAuthenticating(true);
      setAuthError(null);
      try {
        const res = await registerShopApi(payload);
        persistSession(res.access_token, {
          ...res.principal,
          shop_code: res.shop_code || res.principal.shop_code,
          store_name: res.store_name || res.principal.store_name,
        });
        await queryClient.invalidateQueries();
        return { shop_code: res.shop_code };
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Registration failed.';
        setAuthError(msg);
        throw err;
      } finally {
        setIsAuthenticating(false);
      }
    },
    [persistSession, queryClient]
  );

  const setPin = useCallback(
    async (pin: string) => {
      if (!token) throw new Error('Sign in before setting a confirmation PIN.');
      await setMyPin(token, pin);
    },
    [token]
  );

  const logout = useCallback(async () => {
    if (token) {
      await logoutShopApi(token).catch(() => {});
    }
    persistSession(null, null);
    queryClient.clear();
  }, [persistSession, queryClient, token]);

  useEffect(() => {
    let cancelled = false;
    async function restoreSession() {
      setIsAuthenticating(true);
      const savedToken =
        typeof window !== 'undefined' ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY) : null;
      const savedPrincipalRaw =
        typeof window !== 'undefined' ? window.sessionStorage.getItem(PRINCIPAL_STORAGE_KEY) : null;
      let savedPrincipal: AuthPrincipal | null = null;
      if (savedPrincipalRaw) {
        try {
          savedPrincipal = JSON.parse(savedPrincipalRaw) as AuthPrincipal;
        } catch {
          savedPrincipal = null;
        }
      }
      if (!savedToken) {
        if (!cancelled) setIsAuthenticating(false);
        return;
      }
      try {
        const me = await fetchMe(savedToken);
        if (!cancelled) {
          persistSession(savedToken, me);
          setAuthError(null);
        }
      } catch (err) {
        if (cancelled) return;
        // Only clear session when the backend explicitly rejects the token as 401 Unauthorized.
        // Transient 502/500/CORS/network errors during backend restarts must NOT log out the shopkeeper.
        if (err instanceof ApiError && err.status === 401) {
          persistSession(null, null);
        } else if (savedPrincipal) {
          setToken(savedToken);
          setPrincipal(savedPrincipal);
          setAuthError('Unable to reach backend to refresh session. Your session is preserved.');
        }
      } finally {
        if (!cancelled) setIsAuthenticating(false);
      }
    }
    void restoreSession();
    return () => {
      cancelled = true;
    };
  }, [persistSession]);

  useEffect(() => {
    const handleAuthInvalid = (evt: Event) => {
      const detail = (evt as CustomEvent<string | undefined>).detail;
      persistSession(null, null);
      queryClient.clear();
      setAuthError(detail || 'Your session expired. Please sign in again.');
    };
    window.addEventListener('jp:auth-invalid', handleAuthInvalid);
    return () => window.removeEventListener('jp:auth-invalid', handleAuthInvalid);
  }, [persistSession, queryClient]);

  return (
    <AuthContext.Provider
      value={{
        token,
        principal,
        role: principal?.role || 'owner',
        isAuthenticated: Boolean(token && principal),
        isAuthenticating,
        authError,
        login,
        register,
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
