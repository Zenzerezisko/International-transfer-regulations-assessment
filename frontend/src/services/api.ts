import type { ApiError, AssessmentPage, AssessmentResult, AssessmentSubmission } from '../types/models';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
const TIMEOUT_MS = 15_000;

export class RequestError extends Error implements ApiError {
  status?: number;
  fieldErrors?: Record<string, string>;
  details?: unknown;
  constructor(error: ApiError) {
    super(error.message);
    this.name = 'RequestError';
    this.status = error.status;
    this.fieldErrors = error.fieldErrors;
    this.details = error.details;
  }
}

export function mapValidationIssues(detail: unknown): Record<string, string> {
  if (!Array.isArray(detail)) return {};
  return Object.fromEntries(detail.flatMap((item) => {
    if (!item || !Array.isArray(item.loc) || typeof item.msg !== 'string') return [];
    const path = item.loc.filter((part: unknown) => part !== 'body').join('.');
    return path ? [[path, item.msg]] : [];
  }));
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
      signal: init?.signal ?? controller.signal,
    });
    if (!response.ok) {
      let payload: { detail?: unknown } = {};
      try { payload = await response.json() as { detail?: unknown }; } catch { /* empty error body */ }
      const fieldErrors = response.status === 422 ? mapValidationIssues(payload.detail) : undefined;
      const message = response.status === 422
        ? 'Some answers need attention. Check the highlighted fields.'
        : response.status >= 500 ? 'The assessment service is unavailable. Try again shortly.'
          : typeof payload.detail === 'string' ? payload.detail : 'The request could not be completed.';
      throw new RequestError({ message, status: response.status, fieldErrors, details: payload.detail });
    }
    return await response.json() as T;
  } catch (error) {
    if (error instanceof RequestError) throw error;
    const message = error instanceof DOMException && error.name === 'AbortError'
      ? 'The request timed out. Try again.' : 'Cannot reach the assessment service. Check the API connection.';
    throw new RequestError({ message });
  } finally { window.clearTimeout(timeout); }
}

export const api = {
  list: (skip = 0, limit = 20, signal?: AbortSignal) => request<AssessmentPage>(`/api/assessments?skip=${skip}&limit=${limit}`, { signal }),
  get: (id: string, signal?: AbortSignal) => request<AssessmentResult>(`/api/assessments/${encodeURIComponent(id)}`, { signal }),
  create: (input: AssessmentSubmission) => request<AssessmentResult>('/api/assessments', { method: 'POST', body: JSON.stringify(input) }),
  baseUrl: API_BASE,
};
