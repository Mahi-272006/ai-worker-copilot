import type { ApiErrorResponse } from '../backendTypes';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: unknown,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function errorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail) return detail;
  if (detail && typeof detail === 'object' && 'message' in detail &&
      typeof detail.message === 'string') return detail.message;
  if (Array.isArray(detail)) return 'Request validation failed.';
  return fallback;
}

/** The base is the server origin, without the /api prefix. */
export function createApiClient(baseUrl: string, fetcher: typeof fetch = fetch) {
  const base = baseUrl.replace(/\/+$/, '');

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetcher(`${base}${path}`, init);
    const raw = await response.text();
    let body: unknown = null;
    if (raw) {
      try { body = JSON.parse(raw); } catch { body = raw; }
    }
    if (!response.ok) {
      const detail = body && typeof body === 'object' && !Array.isArray(body)
        ? (body as ApiErrorResponse).detail ?? body
        : body;
      throw new ApiError(response.status, detail,
        errorMessage(detail, `Request failed (${response.status})`));
    }
    if (!raw || typeof body === 'string') {
      throw new Error('The API returned an invalid JSON response.');
    }
    return body as T;
  }

  return {
    get: <T>(path: string) => request<T>(path),
    postJson: <T>(path: string, body: unknown) => request<T>(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
    postForm: <T>(path: string, body: FormData) => request<T>(path, { method: 'POST', body }),
  };
}

export const apiClient = createApiClient(import.meta.env.VITE_API_URL ?? '');
