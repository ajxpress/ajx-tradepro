import { create } from "zustand";
import { api, extractErrorMessage } from "./api";

export type User = {
  id: string;
  username: string;
  full_name: string;
  role: string;
  organization_id: string;
  branch_id: string | null;
  is_active: boolean;
  requires_password_change: boolean;
  is_platform_admin: boolean;
  barcode_mode?: boolean;         // <--- NEW
  business_type?: string;         // <--- NEW
  impersonation?: {
    admin_name: string;
    session_id: string | null;
    expires_at: string | null;
    until_ended: boolean;
  } | null;
};

type AuthState = {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  permissions: string[];
  impersonationToken: string | null;
  login: (username: string, password: string) => Promise<boolean>;
  logout: () => void;
  fetchMe: () => Promise<void>;
  fetchPermissions: () => Promise<void>;
  enterImpersonation: (token: string) => Promise<void>;
  exitImpersonation: () => Promise<void>;
  switchBranch: (branchId: string) => Promise<boolean>;
};

// Clear every auth-related key from localStorage
function clearAllAuthStorage() {
  localStorage.removeItem("ajx_token");
  localStorage.removeItem("ajx_refresh_token");
  localStorage.removeItem("ajx_impersonation_token");
  localStorage.removeItem("ajx_admin_backup_token");
  localStorage.removeItem("ajx_admin_backup_refresh_token");
  localStorage.removeItem("ajx_subscription_locked");
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  isAuthenticated: !!localStorage.getItem("ajx_token"),
  isLoading: false,
  error: null,
  permissions: [],
  impersonationToken: localStorage.getItem("ajx_impersonation_token"),

  login: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const response = await api.post("/auth/login", { username, password });
      const { access_token, refresh_token } = response.data;

      localStorage.removeItem("ajx_impersonation_token");
      localStorage.removeItem("ajx_admin_backup_token");
      localStorage.removeItem("ajx_admin_backup_refresh_token");
      localStorage.removeItem("ajx_subscription_locked");

      localStorage.setItem("ajx_token", access_token);
      if (refresh_token) {
        localStorage.setItem("ajx_refresh_token", refresh_token);
      }

      const userResponse = await api.get("/auth/me");
      const user: User = {
        ...userResponse.data,
        username: userResponse.data.email,
      };

      set({
        user,
        isAuthenticated: true,
        isLoading: false,
        impersonationToken: null,
      });

      await get().fetchPermissions();
      return true;
    } catch (err: any) {
      set({
        isLoading: false,
        error: extractErrorMessage(err, "Login failed. Check your credentials."),
      });
      return false;
    }
  },

  logout: () => {
    clearAllAuthStorage();
    set({
      user: null,
      isAuthenticated: false,
      permissions: [],
      impersonationToken: null,
    });
    window.location.href = "/login";
  },

  fetchMe: async () => {
    if (!localStorage.getItem("ajx_token")) return;
    try {
      set({ isLoading: true });
      const response = await api.get("/auth/me");

      const userData: User = {
        ...response.data,
        username: response.data.email,
      };

      set({ user: userData, isAuthenticated: true, isLoading: false });
      await get().fetchPermissions();
    } catch (err) {
      clearAllAuthStorage();
      set({
        user: null,
        isAuthenticated: false,
        isLoading: false,
        permissions: [],
        impersonationToken: null,
      });
    }
  },

  fetchPermissions: async () => {
    try {
      const res = await api.get("/permissions/me");
      set({ permissions: res.data.permissions || [] });
    } catch {
      set({ permissions: [] });
    }
  },

  enterImpersonation: async (token: string) => {
    const currentToken = localStorage.getItem("ajx_token");
    const currentRefresh = localStorage.getItem("ajx_refresh_token");

    if (currentToken) localStorage.setItem("ajx_admin_backup_token", currentToken);
    if (currentRefresh) localStorage.setItem("ajx_admin_backup_refresh_token", currentRefresh);

    localStorage.removeItem("ajx_subscription_locked");
    localStorage.removeItem("ajx_refresh_token");

    localStorage.setItem("ajx_token", token);
    localStorage.setItem("ajx_impersonation_token", token);

    set({ impersonationToken: token });

    const me = await api.get("/auth/me");
    const impersonatedUser: User = {
      ...me.data,
      username: me.data.email,
    };
    set({ user: impersonatedUser, isAuthenticated: true });
    await get().fetchPermissions();
  },

  exitImpersonation: async () => {
    const backupToken = localStorage.getItem("ajx_admin_backup_token");
    const backupRefresh = localStorage.getItem("ajx_admin_backup_refresh_token");
    const impSessionId = get().user?.impersonation?.session_id;

    if (impSessionId && backupToken) {
      try {
        localStorage.setItem("ajx_token", backupToken);

        const resumeRes = await api.post(`/impersonation/${impSessionId}/resume`);
        localStorage.setItem("ajx_token", resumeRes.data.access_token);
        if (resumeRes.data.refresh_token) {
          localStorage.setItem("ajx_refresh_token", resumeRes.data.refresh_token);
        }
      } catch (err) {
        if (backupToken) localStorage.setItem("ajx_token", backupToken);
        if (backupRefresh) localStorage.setItem("ajx_refresh_token", backupRefresh);
      }
    } else {
      if (backupToken) localStorage.setItem("ajx_token", backupToken);
      if (backupRefresh) localStorage.setItem("ajx_refresh_token", backupRefresh);
    }

    localStorage.removeItem("ajx_impersonation_token");
    localStorage.removeItem("ajx_admin_backup_token");
    localStorage.removeItem("ajx_admin_backup_refresh_token");
    localStorage.removeItem("ajx_subscription_locked");
    set({ impersonationToken: null });

    await get().fetchMe();
  },

  switchBranch: async (branchId: string) => {
    try {
      const response = await api.post(`/auth/switch-branch/${branchId}`);
      const { access_token, refresh_token } = response.data;

      if (access_token) {
        localStorage.setItem("ajx_token", access_token);
      }
      if (refresh_token) {
        localStorage.setItem("ajx_refresh_token", refresh_token);
      }

      window.location.reload();
      return true;
    } catch (err: any) {
      const msg = extractErrorMessage(err, "Failed to switch branch");
      set({ error: msg });
      return false;
    }
  },
}));