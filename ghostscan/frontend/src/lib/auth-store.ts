import { create } from "zustand";
import { api, setAccessToken } from "@/lib/api";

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
  logout: () => Promise<void>;
  expireSession: () => void;
  fetchMe: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isLoading: true,

  login: async (email, password) => {
    const response = await api.post("/auth/login", { email, password });
    setAccessToken(response.data.access_token);
    const me = await api.get("/auth/me");
    set({ user: me.data, isLoading: false });
  },

  register: async (email, fullName, password) => {
    await api.post("/auth/register", { email, full_name: fullName, password });
  },

  logout: async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      // Local logout must still complete if the session already expired.
    } finally {
      setAccessToken(null);
      set({ user: null, isLoading: false });
    }
  },

  expireSession: () => {
    setAccessToken(null);
    set({ user: null, isLoading: false });
  },

  fetchMe: async () => {
    try {
      // Refresh cookie is HttpOnly and never exposed to JavaScript. A page
      // reload obtains a new in-memory access token through this endpoint.
      const refreshed = await api.post("/auth/refresh");
      setAccessToken(refreshed.data.access_token);
      const me = await api.get("/auth/me");
      set({ user: me.data, isLoading: false });
    } catch {
      setAccessToken(null);
      set({ user: null, isLoading: false });
    }
  },
}));
