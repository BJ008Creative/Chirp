import { invoke } from "@tauri-apps/api/core";
export type Source = "microphone" | "system_audio";
export type Status = {
  progress?: import("./Models").Progress;
  retry?: boolean;
  state: "idle" | "recording" | "processing";
  source: Source | null;
  mode: "dictation" | "transcription" | "recording" | null;
  keyword: string;
  keyword_warning: boolean;
  error: string | null;
  result: string | null;
};
export type Recording = Pick<Note, "id" | "title" | "source" | "created_at"> & {
  keyword: string;
};
export type Variant = "refined" | "magic";
export type Note = {
  metadata?: {
    source?: {
      models: Record<string, string>;
      drafts: string[];
      notice: string;
    };
    magic?: string;
    refined?: string;
  };
  versions: Partial<Record<Variant, string>>;
  id: string;
  title: string;
  created_at: string;
  source: Source;
  raw_text: string;
  refined_text: string;
};
function request<T>(path: string, body: unknown = null, query = "") {
  return invoke<T>("api", { path, body, query });
}
export const api = {
  generate: (id: string, kind: Variant, content: string) =>
    request<{ content: string }>("/transcripts/generate", {
      id,
      kind,
      content,
    }),
  saveVersion: (id: string, kind: Variant, content: string) =>
    request("/transcripts/version", { id, kind, content }),
  health: () => request<{ status: string }>("/health"),
  status: () => request<Status>("/status"),
  start: (source: Source) =>
    request("/recording/start", {
      source,
      mode: source === "microphone" ? "dictation" : "transcription",
    }),
  saveAudio: (keyword: string) =>
    request("/recording/start", {
      source: "microphone",
      mode: "recording",
      keyword,
    }),
  stop: () => request<Status>("/recording/stop"),
  recordings: () => request<Recording[]>("/recordings"),
  deleteRecording: (id: string) =>
    request<{ id: string }>("/recordings/delete", { id }),
  editTranscript: (id: string, refined_text: string) =>
    request<Pick<Note, "id" | "refined_text">>("/transcripts/edit", {
      id,
      refined_text,
    }),
  deleteTranscript: (id: string) =>
    request<{ id: string }>("/transcripts/delete", { id }),
  rename: (id: string, title: string) =>
    request<{ id: string; title: string }>("/titles/rename", { id, title }),
  notes: (q: string) =>
    request<Note[]>(q ? "/transcripts/search" : "/transcripts", null, q),
};
