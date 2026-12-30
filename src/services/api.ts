const API = "http://127.0.0.1:5757";

export type Track = {
  id: string;
  title: string;
  artist: string;
  duration: number | null;
  thumbnail: string | null;
};

export type QueueItem = Track & { queueItemId: string };
export type RepeatMode = "off" | "all" | "one";

export type QueueState = {
  items: QueueItem[];
  currentIndex: number | null;
  currentItem: QueueItem | null;
  repeatMode: RepeatMode;
  shuffle: boolean;
  autoRelated: boolean;
};

// next/prev/play/jump: `streamUrl` is null when playback should stop
export type QueueResponse = QueueState & { streamUrl: string | null };

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function req<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal
): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  if (!r.ok) throw new ApiError(`${method} ${path} failed (${r.status})`, r.status);
  return r.json() as Promise<T>;
}

const qs = (o: Record<string, boolean | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (v !== undefined) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

// ---- search / stream ----

export async function searchTracks(q: string, signal?: AbortSignal): Promise<Track[]> {
  const r = await fetch(`${API}/search?q=${encodeURIComponent(q)}`, { signal });
  if (!r.ok) throw new ApiError("search failed", r.status);
  return r.json();
}

export async function getStream(
  id: string,
  fresh = false,
  signal?: AbortSignal
): Promise<{ url: string }> {
  return req(`/stream/${id}${qs({ fresh: fresh || undefined })}`, "GET", undefined, signal);
}

// ---- queue ----

export const getQueue = (signal?: AbortSignal) => req<QueueState>("/queue", "GET", undefined, signal);

export const queuePlay = (
  tracks: Track | Track[],
  opts: { autofill?: boolean; replace?: boolean } = {}
) => req<QueueResponse>(`/queue/play${qs(opts)}`, "POST", tracks);

export const queueAdd = (track: Track, playNext = false) =>
  req<QueueState>(`/queue/add${qs({ play_next: playNext })}`, "POST", track);

export const queueNext = (fresh = false) =>
  req<QueueResponse>(`/queue/next${qs({ fresh: fresh || undefined })}`, "POST");

export const queuePrev = (fresh = false) =>
  req<QueueResponse>(`/queue/prev${qs({ fresh: fresh || undefined })}`, "POST");

export const queueJump = (queueItemId: string) =>
  req<QueueResponse>(`/queue/jump/${queueItemId}`, "POST");

export const queueRemove = (queueItemId: string) =>
  req<QueueState>(`/queue/remove/${queueItemId}`, "POST");

export const queueClear = (keepCurrent = true) =>
  req<QueueState>(`/queue/clear${qs({ keep_current: keepCurrent })}`, "POST");

export const queueSettings = (s: {
  repeatMode?: RepeatMode;
  shuffle?: boolean;
  autoRelated?: boolean;
}) => req<QueueState>("/queue/settings", "POST", s);

// ---- util ----

export function fmt(sec: number | null | undefined) {
  if (!sec || !isFinite(sec)) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}