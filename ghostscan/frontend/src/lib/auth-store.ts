import { create } from "zustand";
import { api } from "@/lib/api";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "analyst" | "viewer";
  is_active: boolean;
  avatar_url?: string | null;
}

interface AuthState {
  user: AuthUser | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => void;
  fetchMe: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isLoading: true,

  login: async (email, password) => {
    const res = await api.post("/auth/login", { email, password });
    localStorage.setItem("ghostscan_access_token", res.data.access_token);
    localStorage.setItem("ghostscan_refresh_token", res.data.refresh_token);
    const me = await api.get("/auth/me");
    set({ user: me.data, isLoading: false });
  },

  register: async (email, fullName, password) => {
    await api.post("/auth/register", { email, full_name: fullName, password });
  },

  logout: () => {
    localStorage.removeItem("ghostscan_access_token");
    localStorage.removeItem("ghostscan_refresh_token");
    set({ user: null, isLoading: false });
  },

  fetchMe: async () => {
    const token = localStorage.getItem("ghostscan_access_token");
    if (!token) {
      set({ isLoading: false });
      return;
    }
    try {
      const me = await api.get("/auth/me");
      set({ user: me.data, isLoading: false });
    } catch {
      set({ user: null, isLoading: false });
    }
  },
}));
