import axios from "axios";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const api = axios.create({
  baseURL: API_BASE_URL,
});

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("ghostscan_access_token");
    if (token) {
      const header = process.env.NEXT_PUBLIC_PREVIEW_AUTH_HEADER === "true"
        ? "X-GhostScan-Authorization" : "Authorization";
      config.headers[header] = `Bearer ${token}`;
    }
  }
  return config;
});

// On a 401, clear stale tokens and bounce to login rather than looping
// silently — keeps the "who am I" state honest across the app.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && typeof window !== "undefined") {
      localStorage.removeItem("ghostscan_access_token");
      localStorage.removeItem("ghostscan_refresh_token");
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);
