"use client";

import { useCallback, useEffect, useState } from "react";

import { getStoredToken, setStoredToken } from "@/lib/api-client";
import { authService } from "@/services/auth-service";
import type { HealthResponse, UserProfile } from "@/types/cms";

export function useAuth() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await authService.healthCheck();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  }, []);

  const loadSession = useCallback(async () => {
    setLoading(true);
    await refreshHealth();
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await authService.getMe(token);
      setUser(profile);
      setError(null);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [refreshHealth]);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  const login = useCallback(async (email: string, password: string) => {
    setError(null);
    const res = await authService.login({ email, password });
    setStoredToken(res.access_token);
    setUser(res.user);
    return res;
  }, []);

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
    }) => {
      setError(null);
      const res = await authService.register(payload);
      setStoredToken(res.access_token);
      setUser(res.user);
      return res;
    },
    []
  );

  const logout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
  }, []);

  return {
    user,
    health,
    loading,
    error,
    setError,
    login,
    register,
    logout,
    refreshHealth,
  };
}
