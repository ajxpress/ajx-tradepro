import { create } from "zustand";
import { api } from "./api";

export type User = {
  id: string;
  username: string; // Mapped from backend 'email' field
  full_name: string;
  role: string;
  organization_id: string;
  branch_id: string | null;
};

type AuthState = {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<boolean>;
  logout: () => void;
  fetchMe: () => Promise<void>;
};

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: !!localStorage.getItem("ajx_token"),
  isLoading: false,
  error: null,

  login: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const response = await api.post("/auth/login", { username, password });
      const { access_token } = response.data;

      // Save token
      localStorage.setItem("ajx_token", access_token);

      // Fetch user details to populate the store
      const userResponse = await api.get("/auth/me");
      // Map backend 'email' to frontend 'username'
      const user = { ...userResponse.data, username: userResponse.data.email };

      set({ user, isAuthenticated: true, isLoading: false });
      return true;
    } catch (err: any) {
      set({
        isLoading: false,
        error: err.response?.data?.detail || "Login failed. Check your credentials."
      });
      return false;
    }
  },

  logout: () => {
    localStorage.removeItem("ajx_token");
    set({ user: null, isAuthenticated: false });
    window.location.href = "/login";
  },

  fetchMe: async () => {
    if (!localStorage.getItem("ajx_token")) return;
    try {
      set({ isLoading: true });
      const response = await api.get("/auth/me");

      // Map backend 'email' to frontend 'username'
      const userData = { ...response.data, username: response.data.email };

      set({ user: userData, isAuthenticated: true, isLoading: false });
    } catch (err) {
      // If fetching fails (e.g. token expired), logout
      localStorage.removeItem("ajx_token");
      set({ user: null, isAuthenticated: false, isLoading: false });
    }
  },
}));