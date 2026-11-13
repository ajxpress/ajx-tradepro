import axios from "axios";

// Create an axios instance pointing to our backend API
export const api = axios.create({
  baseURL: "/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
});

// Request Interceptor: Attach the token to every request
api.interceptors.request.use((config) => {
  // Get token from localStorage (we'll save it there on login)
  const token = localStorage.getItem("ajx_token");
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response Interceptor: Handle 401 (Unauthorized) and 402 (Subscription Lockout)
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Token expired or invalid -> clear token and redirect to login
      localStorage.removeItem("ajx_token");
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    } else if (error.response?.status === 402) {
      // Subscription Locked out (Phase 8)
      // In a full app, we'd redirect to a billing page. For now, alert.
      console.warn("Subscription expired:", error.response.data);
      alert("Your subscription has expired. Please contact support or pay your invoice.");
    }
    return Promise.reject(error);
  }
);