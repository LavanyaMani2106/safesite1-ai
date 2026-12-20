import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { User } from '../types';
import * as api from '../services/api';

interface AuthContextType {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, pass: string) => Promise<User>;
  register: (input: api.RegisterInput) => Promise<User>;
  updateUser: (user: User) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    let active = true;

    const restoreSession = async () => {
      const savedToken = localStorage.getItem('safesite_auth_token');
      if (!savedToken) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        // Do not trust a cached user object by itself; ask the backend to validate the token.
        const currentUser = await api.getCurrentUser();
        if (!active) return;
        setToken(savedToken);
        setUser(currentUser);
        localStorage.setItem('safesite_auth_user', JSON.stringify(currentUser));
      } catch {
        localStorage.removeItem('safesite_auth_token');
        localStorage.removeItem('safesite_auth_user');
        if (active) {
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setIsLoading(false);
      }
    };

    void restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const login = async (email: string, pass: string): Promise<User> => {
    setIsLoading(true);
    try {
      const response = await api.login({ email, password: pass });
      setUser(response.user);
      setToken(response.token);
      localStorage.setItem('safesite_auth_token', response.token);
      localStorage.setItem('safesite_auth_user', JSON.stringify(response.user));
      return response.user;
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (input: api.RegisterInput): Promise<User> => {
    setIsLoading(true);
    try {
      const response = await api.register(input);
      setUser(response.user);
      setToken(response.token);
      localStorage.setItem('safesite_auth_token', response.token);
      localStorage.setItem('safesite_auth_user', JSON.stringify(response.user));
      return response.user;
    } finally {
      setIsLoading(false);
    }
  };

  const updateUser = (next: User) => {
    setUser(next);
    localStorage.setItem('safesite_auth_user', JSON.stringify(next));
  };

  const logout = () => {
    setUser(null);
    setToken(null);
    localStorage.removeItem('safesite_auth_token');
    localStorage.removeItem('safesite_auth_user');
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!token && !!user,
        isLoading,
        login,
        register,
        updateUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
