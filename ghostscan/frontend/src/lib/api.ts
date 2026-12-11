import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

let accessToken: string | null = null;
let refreshInFlight: Promise<string> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  const responseData: unknown = axios.isAxiosError(error) ? error.response?.data : undefined;
  if (!responseData || typeof responseData !== "object" || !("detail" in responseData)) {
    return fallback;
  }

  const detail = (responseData as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((issue: unknown) => {
      if (typeof issue === "string") return issue;
      if (issue && typeof issue === "object" && "msg" in issue && typeof issue.msg === "string") {
        return issue.msg;
      }
      return null;
    }).filter((message): message is string => message !== null && message.length > 0);
    if (messages.length > 0) return messages.join("; ");
  }
  return fallback;
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

const refreshClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) {
    const header = process.env.NEXT_PUBLIC_PREVIEW_AUTH_HEADER === "true"
      ? "X-GhostScan-Authorization"
      : "Authorization";
    config.headers.set(header, `Bearer ${accessToken}`);
  }
  return config;
});

function isAuthEndpoint(url?: string) {
  return Boolean(url && ["/auth/login", "/auth/register", "/auth/refresh"].some((path) => url.includes(path)));
}

function notifySessionExpired() {
  if (typeof window !== "undefined" && window.location.pathname !== "/login") {
    window.dispatchEvent(new Event("ghostscan:session-expired"));
  }
}

async function rotateAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    refreshInFlight = refreshClient.post("/auth/refresh").then((response) => {
      const token = response.data?.access_token;
      if (typeof token !== "string" || token.length === 0) {
        throw new Error("Refresh response did not contain an access token");
      }
      setAccessToken(token);
      return token;
    }).finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _ghostScanRetried?: boolean }) | undefined;
    if (error.response?.status !== 401 || !original || isAuthEndpoint(original.url) || !accessToken) {
      return Promise.reject(error);
    }
    if (original._ghostScanRetried) {
      setAccessToken(null);
      notifySessionExpired();
      return Promise.reject(error);
    }

    original._ghostScanRetried = true;
    try {
      const token = await rotateAccessToken();
      const header = process.env.NEXT_PUBLIC_PREVIEW_AUTH_HEADER === "true"
        ? "X-GhostScan-Authorization"
        : "Authorization";
      original.headers.set(header, `Bearer ${token}`);
      return api(original);
    } catch (refreshError) {
      setAccessToken(null);
      notifySessionExpired();
      return Promise.reject(refreshError);
    }
  }
);
