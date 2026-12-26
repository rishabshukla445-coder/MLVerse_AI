import { clearAuth, getToken } from "@/lib/auth";
import { getClientId } from "@/lib/clientId";
import { getVerified } from "@/lib/captcha";
import type {
  AlgorithmInfo,
  ApiErrorBody,
  ChatMessage,
  ChatReply,
  CompareOut,
  DatasetSummary,
  Envelope,
  AuthOut,
  CaptchaVerifyOut,
  PublicConfig,
  ProgressSync,
  SearchOut,
  SearchRequestBody,
  ExplorerInfo,
  ExplorerResult,
  Experiment,
  ExperimentRequest,
  HealthStatus,
  InterviewItem,
  LessonDetail,
  PredictOut,
  QuizItem,
  ReadyStatus,
  SampleInfo,
  Syllabus,
} from "@/types/api";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"
).replace(/\/$/, "");

const DEFAULT_TIMEOUT_MS = 10_000;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number | null,
    readonly requestId?: string,
    readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiRequest<T>(
  path: string,
  options: {
    signal?: AbortSignal;
    timeoutMs?: number;
    method?: "GET" | "POST" | "PUT" | "DELETE";
    json?: unknown;
    form?: FormData;
    captchaToken?: string;
  } = {},
): Promise<Envelope<T>> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  options.signal?.addEventListener("abort", () => controller.abort());

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method: options.method ?? "GET",
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        "X-Client-Id": getClientId(),
        ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
        ...(options.json !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(options.captchaToken ? { "X-Captcha-Token": options.captchaToken } : {}),
        ...(getVerified() ? { "X-Captcha-Verified": getVerified() as string } : {}),
      },
      body: options.form ?? (options.json !== undefined ? JSON.stringify(options.json) : undefined),
    });
  } catch (err) {
    if (options.signal?.aborted) throw err;
    const timedOut = controller.signal.aborted;
    throw new ApiError(
      timedOut
        ? "This is taking longer than expected. Please try again."
        : "We can't connect right now. Check your internet connection and try again.",
      timedOut ? "timeout" : "network_unavailable",
      null,
    );
  } finally {
    clearTimeout(timeout);
  }

  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && getToken() && path !== "/auth/login") clearAuth();
    const e = body as ApiErrorBody | null;
    const ra = res.status === 503 ? Number.parseInt(res.headers.get("Retry-After") ?? "", 10) : NaN;
    throw new ApiError(
      e?.error?.message ?? `Request failed with status ${res.status}.`,
      e?.error?.code ?? "http_error",
      res.status,
      e?.request_id,
      Number.isFinite(ra) ? ra : undefined,
    );
  }
  return body as Envelope<T>;
}

const apiGet = <T,>(path: string, options: { signal?: AbortSignal; timeoutMs?: number } = {}) =>
  apiRequest<T>(path, options);

const LONG = 130_000;

let publicConfigPromise: Promise<PublicConfig> | null = null;

/** Cached public config. A failed fetch is not cached. */
export function getPublicConfig(): Promise<PublicConfig> {
  if (!publicConfigPromise) {
    publicConfigPromise = apiRequest<PublicConfig>("/config/public")
      .then((r) => r.data)
      .catch((err) => {
        publicConfigPromise = null;
        throw err;
      });
  }
  return publicConfigPromise;
}

export function resetPublicConfigCache(): void {
  publicConfigPromise = null;
}

export const verifyCaptcha = (token: string) =>
  apiRequest<CaptchaVerifyOut>("/captcha/verify", { method: "POST", json: { token }, captchaToken: token });

export const api = {
  health: (signal?: AbortSignal) => apiGet<HealthStatus>("/health", { signal }),
  ready: (signal?: AbortSignal) => apiGet<ReadyStatus>("/ready", { signal }),
  syllabus: (signal?: AbortSignal) => apiGet<Syllabus>("/syllabus", { signal }),
  lesson: (slug: string, signal?: AbortSignal) =>
    apiGet<LessonDetail>(`/lessons/${encodeURIComponent(slug)}`, { signal }),
  quiz: (signal?: AbortSignal) => apiGet<QuizItem[]>("/quiz", { signal }),
  interview: (signal?: AbortSignal) => apiGet<InterviewItem[]>("/interview", { signal }),
  samples: (signal?: AbortSignal) => apiGet<SampleInfo[]>("/datasets/samples", { signal }),
  loadSample: (key: string) =>
    apiRequest<DatasetSummary>(`/datasets/samples/${encodeURIComponent(key)}`, { method: "POST" }),
  uploadDataset: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<DatasetSummary>("/datasets", { method: "POST", form, timeoutMs: 60_000 });
  },
  algorithms: (signal?: AbortSignal) => apiGet<AlgorithmInfo[]>("/algorithms", { signal }),
  train: (body: ExperimentRequest) =>
    apiRequest<Experiment>("/experiments", { method: "POST", json: body, timeoutMs: LONG }),
  experiments: (signal?: AbortSignal) => apiGet<Experiment[]>("/experiments", { signal }),
  predict: (id: string, values: Record<string, unknown>) =>
    apiRequest<PredictOut>(`/experiments/${id}/predict`, { method: "POST", json: { values } }),
  deleteExperiments: (ids: string[]) =>
    apiRequest<{ deleted: number }>("/experiments/delete", { method: "POST", json: { experiment_ids: ids } }),
  compare: (ids: string[]) =>
    apiRequest<CompareOut>("/compare", { method: "POST", json: { experiment_ids: ids } }),
  explorerAlgorithms: (signal?: AbortSignal) => apiGet<ExplorerInfo[]>("/explorer/algorithms", { signal }),
  explorerRun: (
    body: { algorithm: string; dataset: string; params: Record<string, number | string>; seed: number; noise: number; n_samples: number },
    signal?: AbortSignal,
  ) => apiRequest<ExplorerResult>("/explorer/run", { method: "POST", json: body, signal }),
  register: (email: string, password: string, display_name: string, captchaToken?: string) =>
    apiRequest<AuthOut>("/auth/register", { method: "POST", json: { email, password, display_name }, captchaToken }),
  login: (email: string, password: string, captchaToken?: string) =>
    apiRequest<AuthOut>("/auth/login", { method: "POST", json: { email, password }, captchaToken }),
  getProgress: (signal?: AbortSignal) => apiGet<ProgressSync>("/me/progress", { signal }),
  putProgress: (body: ProgressSync) => apiRequest<ProgressSync>("/me/progress", { method: "PUT", json: body }),
  search: (body: SearchRequestBody) =>
    apiRequest<SearchOut>("/experiments/search", { method: "POST", json: body, timeoutMs: LONG }),
  downloadModel: async (id: string): Promise<Blob> => {
    const token = getToken();
    const res = await fetch(`${API_BASE_URL}/experiments/${id}/model`, {
      headers: { "X-Client-Id": getClientId(), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
    if (!res.ok) throw new ApiError("The model could not be downloaded. It may have expired.", "download_failed", res.status);
    return res.blob();
  },
  chat: (messages: ChatMessage[], topic?: string, captchaToken?: string) =>
    apiRequest<ChatReply>("/tutor/chat", {
      method: "POST",
      json: { messages, topic },
      captchaToken,
      timeoutMs: 70_000,
    }),
};
