/**
 * Minimal typed API client for the FastAPI backend.
 * Base URL comes from VITE_API_BASE (defaults to the local backend).
 */

const API_BASE: string = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export interface HealthResponse {
  status: "ok" | "degraded";
  database: "up" | "down";
  app: string;
  version: string;
}

/** One recognized word/line segment: [x1, y1, x2, y2] pixels + confidence. */
export interface OcrWord {
  text: string;
  bbox: [number, number, number, number];
  confidence: number;
}

export interface OcrPage {
  page: number;
  text: string;
  words: OcrWord[];
}

export interface UploadResponse {
  id: string;
  filename: string;
  mime_type: string;
  page_count: number;
  file_path: string;
  pages: string[]; // e.g. "uploads/{id}/page_001.png"
  ocr_engine: string;
  ocr: OcrPage[];
  status: string;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new ApiError(0, "Cannot reach the API server. Is the backend running?");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

/**
 * Upload one file to POST /upload with progress reporting.
 *
 * Uses XMLHttpRequest (fetch has no upload progress). The backend runs
 * preprocess + OCR synchronously, so once the transfer reaches 100% the
 * request waits in "processing" until the JSON response arrives.
 */
export function uploadFile(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/upload`);
    xhr.responseType = "text";

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress?.(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error body */
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as UploadResponse);
      } else {
        const detail =
          (body as { detail?: string } | null)?.detail ??
          `Upload failed (HTTP ${xhr.status})`;
        reject(new ApiError(xhr.status, detail));
      }
    };

    xhr.onerror = () =>
      reject(new ApiError(0, "Cannot reach the API server. Is the backend running?"));
    xhr.ontimeout = () => reject(new ApiError(0, "Upload timed out."));

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

/** Absolute URL for a file path returned by the API (e.g. uploads/{id}/page_001.png). */
export function mediaUrl(path: string): string {
  return `${API_BASE}/${path}`;
}

export const api = {
  base: API_BASE,
  get: <T>(path: string) => request<T>(path),
};
