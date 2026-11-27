import axios from "axios";

// Use the environment variable if on production (Render), fallback to local proxy for dev
export const API_BASE_URL = import.meta.env.VITE_API_URL || "/api/v1";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

// Request Interceptor: Attach the token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("ajx_token");
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// ============================================================
// Silent Token Refresh Logic
// ============================================================
let isRefreshing = false;
let refreshSubscribers: ((token: string) => void)[] = [];

function subscribeTokenRefresh(cb: (token: string) => void) {
  refreshSubscribers.push(cb);
}

function onRefreshed(token: string) {
  refreshSubscribers.forEach((cb) => cb(token));
  refreshSubscribers = [];
}

// ============================================================
// Subscription lock code recognition
// ============================================================
const LOCK_CODES = new Set([
  "SUBSCRIPTION_LOCKED",
  "SUBSCRIPTION_CANCELLED",
  "TRIAL_EXPIRED",
  "NO_SUBSCRIPTION",
  "SUBSCRIPTION_ACCESS_DENIED",
  "SUBSCRIPTION_READ_ONLY",
]);

// Response Interceptor
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error.response?.status;
    const detail = error.response?.data?.detail;
    const originalRequest = error.config;

    // ---- 401: Try silent refresh, then retry ----
    if (status === 401 && !originalRequest._retry) {
      const refreshToken = localStorage.getItem("ajx_refresh_token");

      // If no refresh token available, or we already tried to refresh, log out
      if (!refreshToken) {
        localStorage.removeItem("ajx_token");
        localStorage.removeItem("ajx_impersonation_token");
        localStorage.removeItem("ajx_admin_backup_token");
        localStorage.removeItem("ajx_subscription_locked");
        if (window.location.pathname !== "/login") {
          window.location.href = "/login";
        }
        return Promise.reject(error);
      }

      originalRequest._retry = true;

      if (!isRefreshing) {
        isRefreshing = true;
        try {
          // Use API_BASE_URL here so it hits the backend, not the frontend domain
          const refreshRes = await axios.post(`${API_BASE_URL}/auth/refresh`, {
            refresh_token: refreshToken,
          });
          const newToken = refreshRes.data.access_token;
          const newRefresh = refreshRes.data.refresh_token;
          localStorage.setItem("ajx_token", newToken);
          if (newRefresh) localStorage.setItem("ajx_refresh_token", newRefresh);
          isRefreshing = false;
          onRefreshed(newToken);
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
          return api(originalRequest);
        } catch (refreshError) {
          isRefreshing = false;
          localStorage.removeItem("ajx_token");
          localStorage.removeItem("ajx_refresh_token");
          if (window.location.pathname !== "/login") {
            window.location.href = "/login";
          }
          return Promise.reject(refreshError);
        }
      }

      // If a refresh is already happening, queue this request
      return new Promise((resolve) => {
        subscribeTokenRefresh((token: string) => {
          originalRequest.headers.Authorization = `Bearer ${token}`;
          resolve(api(originalRequest));
        });
      });
    }

    // ---- 403: subscription lockout ----
    if (status === 403 && detail && typeof detail === "object") {
      if (LOCK_CODES.has(detail.code)) {
        localStorage.setItem("ajx_subscription_locked", detail.code);
        window.dispatchEvent(
          new CustomEvent("ajx:subscription-locked", {
            detail: { code: detail.code, message: detail.message },
          })
        );
      }
    }

    if (
      status === 403 &&
      typeof detail === "string" &&
      detail.toLowerCase().includes("read-only")
    ) {
      localStorage.setItem("ajx_subscription_locked", "SUBSCRIPTION_READ_ONLY");
      window.dispatchEvent(
        new CustomEvent("ajx:subscription-locked", {
          detail: { code: "SUBSCRIPTION_READ_ONLY", message: detail },
        })
      );
    }

    if (status === 402) {
      const code = "SUBSCRIPTION_LOCKED";
      const message =
        typeof detail === "string"
          ? detail
          : detail?.message || "Your subscription has expired. Please renew to continue.";
      localStorage.setItem("ajx_subscription_locked", code);
      window.dispatchEvent(
        new CustomEvent("ajx:subscription-locked", {
          detail: { code, message },
        })
      );
    }

    return Promise.reject(error);
  }
);

// ============================================================
// Error extraction helper
// ============================================================
export function extractErrorMessage(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    if (typeof detail.message === "string" && detail.message.trim()) {
      return detail.message;
    }
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d: any) => d.msg || d.message || JSON.stringify(d))
      .filter(Boolean)
      .join(" · ");
  }
  if (typeof err?.message === "string" && err.message.trim()) {
    return err.message;
  }
  return fallback;
}

// ============================================================
// M-Pesa STK Push (Phase M3)
// ============================================================

export interface StkPushPayload {
  phone: string;
  channel_type: "TILL" | "PAYBILL" | "POCHI";
  account_number?: string; // only required for PAYBILL
}

export interface StkPushResponse {
  success: boolean;
  mpesa_attempt_id: string;
  checkout_request_id: string;
  message: string;
}

export interface MpesaStatusResponse {
  mpesa_transaction_id: string;
  status:
  | "PENDING"
  | "SUCCESS"
  | "FAILED"
  | "CANCELLED"
  | "RECONCILIATION_REQUIRED";
  result_code: string | null;
  result_desc: string | null;
  receipt_number: string | null;
  order_status: string;
  reconciliation_required?: boolean;
}

export async function sendMpesaStkPush(
  orderId: string,
  payload: StkPushPayload
): Promise<StkPushResponse> {
  const { data } = await api.post<StkPushResponse>(
    `/pos/orders/${orderId}/mpesa-stk-push`,
    payload
  );
  return data;
}

export async function getMpesaStatus(
  orderId: string
): Promise<MpesaStatusResponse> {
  const { data } = await api.get<MpesaStatusResponse>(
    `/pos/orders/${orderId}/mpesa-status`
  );
  return data;
}