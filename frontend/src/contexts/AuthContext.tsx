import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { User, LoginCredentials, RegisterData } from '../types/Person';
import { authAPI } from '../services/api';

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  loginWithGoogle: (credential: string) => Promise<void>;
  loginWithPhone: (idToken: string, firstName?: string, lastName?: string) => Promise<'signedIn' | 'needName'>;
  register: (data: RegisterData) => Promise<any>;
  logout: () => void;
  startSession: (user: User) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is stored in localStorage
    const storedUser = localStorage.getItem('user');
    if (storedUser) {
      const parsed = JSON.parse(storedUser);
      if (parsed?.token) {
        setUser(parsed);
      } else {
        // Saved before sign-in tokens existed: ask them to log in again
        localStorage.removeItem('user');
      }
    }
    setLoading(false);
  }, []);

  const login = async (credentials: LoginCredentials) => {
    try {
      const response = await authAPI.login(credentials);
      const loggedInUser = response.data.user;
      setUser(loggedInUser);
      localStorage.setItem('user', JSON.stringify(loggedInUser));
    } catch (error) {
      console.error('Login failed:', error);
      throw error;
    }
  };

  // Google gives the page an ID token; the server checks it and returns our own sign-in token
  const loginWithGoogle = async (credential: string) => {
    const response = await authAPI.google(credential);
    const signedIn = response.data.user;
    setUser(signedIn);
    localStorage.setItem('user', JSON.stringify(signedIn));
  };

  // Firebase gives the page an ID token for a phone number; a number we don't know yet needs a name first
  const loginWithPhone = async (idToken: string, firstName?: string, lastName?: string) => {
    const { data } = await authAPI.phone(idToken, firstName, lastName);
    if ('needName' in data && data.needName) return 'needName' as const;
    const signedIn = (data as { user: User }).user;
    setUser(signedIn);
    localStorage.setItem('user', JSON.stringify(signedIn));
    return 'signedIn' as const;
  };

  const register = async (data: RegisterData) => {
    try {
      const response = await authAPI.register(data);
      const result = response.data;

      // If no match was found, user is automatically logged in with new person
      if (!result.requiresClaim) {
        setUser(result);
        localStorage.setItem('user', JSON.stringify(result));
      }

      // Return the result so Auth component can handle claim confirmation
      return result;
    } catch (error) {
      console.error('Registration failed:', error);
      throw error;
    }
  };

  // Sign in with a user (and token) the server already returned, e.g. after registration
  const startSession = (sessionUser: User) => {
    const { id, email, phone, phoneVerified, firstName, lastName, birthday, createdAt, token } = sessionUser;
    const stored = { id, email, phone, phoneVerified, firstName, lastName, birthday, createdAt, token };
    setUser(stored);
    localStorage.setItem('user', JSON.stringify(stored));
  };

  const logout = () => {
    setUser(null);
    localStorage.removeItem('user');
  };

  const value = {
    user,
    loading,
    login,
    loginWithGoogle,
    loginWithPhone,
    register,
    logout,
    startSession,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
