import { create } from 'zustand';
import type { User, UserRole } from '../types/contracts';

const STORAGE_KEY = 'warroom.auth.v1';

interface PersistedAuth {
  token: string;
  user: User;
}

function loadInitialAuth(): PersistedAuth | null {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) {
      return null;
    }
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PersistedAuth;
    if (parsed && typeof parsed.token === 'string' && parsed.user?.id) {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

function persistAuth(data: PersistedAuth | null): void {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) {
      return;
    }
    if (!data) {
      window.sessionStorage.removeItem(STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data));
    }
  } catch {
    // Ignore storage quota errors in restricted environments
  }
}

export interface AuthState {
  token: string | null;
  user: User | null;
  setAuth: (token: string, user: User) => void;
  setUser: (user: User) => void;
  clearAuth: () => void;
  hasRole: (...roles: UserRole[]) => boolean;
}

const initial = loadInitialAuth();

export const useAuthStore = create<AuthState>((set, get) => ({
  token: initial?.token ?? null,
  user: initial?.user ?? null,

  setAuth: (token, user) => {
    persistAuth({ token, user });
    set({ token, user });
  },

  setUser: (user) => {
    const token = get().token;
    if (token) {
      persistAuth({ token, user });
    }
    set({ user });
  },

  clearAuth: () => {
    persistAuth(null);
    set({ token: null, user: null });
  },

  hasRole: (...roles) => {
    const role = get().user?.role;
    return role ? roles.includes(role) : false;
  },
}));

export function hasRole(user: User | null, ...roles: UserRole[]): boolean {
  return user ? roles.includes(user.role) : false;
}

export function canRespond(user: User | null): boolean {
  return hasRole(user, 'responder', 'approver', 'admin');
}

export function canApprove(user: User | null): boolean {
  return hasRole(user, 'approver', 'admin');
}

export function isAdmin(user: User | null): boolean {
  return hasRole(user, 'admin');
}
