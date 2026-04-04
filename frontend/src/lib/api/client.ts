import axios, { type AxiosInstance, type AxiosRequestConfig, type AxiosResponse } from "axios";

const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("financeall_access_token");
}

function setAccessToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("financeall_access_token", token);
}

function clearTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("financeall_access_token");
  localStorage.removeItem("financeall_refresh_token");
}

export { setAccessToken, clearTokens };

const apiClient: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

// Request interceptor — inject auth token
apiClient.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor — handle 401, refresh token
apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error) => {
    const originalRequest = error.config as AxiosRequestConfig & { _retry?: boolean };

    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;

      const refreshToken =
        typeof window !== "undefined"
          ? localStorage.getItem("financeall_refresh_token")
          : null;

      if (refreshToken) {
        try {
          const { data } = await axios.post(`${BASE_URL}/auth/refresh`, { refreshToken });
          setAccessToken(data.accessToken);
          if (originalRequest.headers) {
            originalRequest.headers.Authorization = `Bearer ${data.accessToken}`;
          }
          return apiClient(originalRequest);
        } catch {
          clearTokens();
          window.location.href = "/sign-in";
        }
      } else {
        clearTokens();
        if (typeof window !== "undefined") {
          window.location.href = "/sign-in";
        }
      }
    }

    return Promise.reject(error);
  }
);

export default apiClient;

// Helper to upload files with multipart/form-data
export async function uploadFile(
  endpoint: string,
  formData: FormData
): Promise<AxiosResponse> {
  const token = getAccessToken();
  return apiClient.post(endpoint, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
}
