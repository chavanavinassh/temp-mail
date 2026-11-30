import React, { useState, useEffect, useCallback } from 'react';
import { authApi } from '../api';
import type { UserPublic, AuthSuccessResponse } from '../api';
import { AuthContext } from './auth-context';

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(() =>
    localStorage.getItem('auth_access_token')
  );
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const saveAuthSession = (data: AuthSuccessResponse) => {
    localStorage.setItem('auth_access_token', data.access_token);
    localStorage.setItem('auth_refresh_token', data.refresh_token);
    setAccessToken(data.access_token);
    setUser(data.user);
  };

  const clearAuthSession = () => {
    localStorage.removeItem('auth_access_token');
    localStorage.removeItem('auth_refresh_token');
    setAccessToken(null);
    setUser(null);
  };

  // Restore session on mount
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = localStorage.getItem('auth_access_token');
      const refreshToken = localStorage.getItem('auth_refresh_token');

      if (storedToken) {
        try {
          const res = await authApi.getMe();
          setUser(res.data);
          setIsLoading(false);
          return;
        } catch {
          // Access token might be expired, attempt refresh
        }
      }

      if (refreshToken) {
        try {
          const refreshRes = await authApi.refresh(refreshToken);
          saveAuthSession(refreshRes.data);
        } catch {
          clearAuthSession();
        }
      } else {
        clearAuthSession();
      }
      setIsLoading(false);
    };

    initAuth();
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await authApi.login(email, password);
    saveAuthSession(res.data);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    const res = await authApi.register(email, password);
    saveAuthSession(res.data);
  }, []);

  const logout = useCallback(async () => {
    const refreshToken = localStorage.getItem('auth_refresh_token') || undefined;
    try {
      await authApi.logout(refreshToken);
    } catch {
      // Ignore network errors on logout
    } finally {
      clearAuthSession();
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken,
        isLoading,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
