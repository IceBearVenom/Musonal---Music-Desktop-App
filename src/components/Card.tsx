import { useEffect, useRef, useState } from "react";
import { listen } from "@tauri-apps/api/event";
import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import {
    ApiError,
    fmt,
    getQueue,
    getStream,
    queueNext,
    queuePlay,
    queuePrev,
    type QueueResponse,
    type QueueState,
    type Track,
} from "../services/api";
import Marquee from "./Marque";

const glass =
  "flex items-center justify-center rounded-full bg-neutral/20 text-white backdrop-blur-md transition hover:bg-white/50 active:scale-95";

const RETRY_DELAYS_MS = [0, 1000, 2500];

const sleep = (ms: number, signal: AbortSignal) =>
    new Promise<void>((resolve, reject) => {
        if (signal.aborted) return reject(new DOMException("Aborted", "AbortError"));
        if (ms <= 0) return resolve();
        const timer = setTimeout(() => {
            signal.removeEventListener("abort", onAbort);
            resolve();
        }, ms);
        const onAbort = () => {
            clearTimeout(timer);
            reject(new DOMException("Aborted", "AbortError"));
        };
        signal.addEventListener("abort", onAbort, { once: true });
    });

export default function Card() {
    const audioRef = useRef<HTMLAudioElement>(null);
    const reqId = useRef(0); // latest queue request wins; older responses are ignored
    const abortRef = useRef<AbortController | null>(null);
    const recoveringId = useRef<number | null>(null);
    const trackRef = useRef<QueueState["currentItem"]>(null);
    const lastTimeRef = useRef(0);

    const [hovered, setHovered] = useState(false);

    const [queue, setQueue] = useState<QueueState | null>(null);
    const [playing, setPlaying] = useState(false);
    const [time, setTime] = useState({ cur: 0, dur: 0 });
    const [error, setError] = useState<string | null>(null);
    const [volume, setVolume] = useState(() => Number(localStorage.getItem("vol") ?? 0.8));

    const track = queue?.currentItem ?? null;

    const resetAbort = () => {
        abortRef.current?.abort();
        const ctrl = new AbortController();
        abortRef.current = ctrl;
        return ctrl.signal;
    };

    const loadAndPlay = async (
        a: HTMLAudioElement,
        url: string,
        resumeAt: number,
        id: number,
        signal: AbortSignal
    ) => {
        a.src = url;
        if (resumeAt > 0) {
            await new Promise<void>((resolve, reject) => {
                if (signal.aborted) return reject(new DOMException("Aborted", "AbortError"));
                const cleanup = () => {
                    a.removeEventListener("loadedmetadata", onLoaded);
                    a.removeEventListener("error", onErr);
                    signal.removeEventListener("abort", onAbort);
                };
                const onLoaded = () => {
                    cleanup();
                    resolve();
                };
                const onErr = () => {
                    cleanup();
                    reject(new Error("Audio failed to load metadata"));
                };
                const onAbort = () => {
                    cleanup();
                    reject(new DOMException("Aborted", "AbortError"));
                };
                a.addEventListener("loadedmetadata", onLoaded, { once: true });
                a.addEventListener("error", onErr, { once: true });
                signal.addEventListener("abort", onAbort, { once: true });
                a.load();
            });
            if (id !== reqId.current || signal.aborted) return;
            const maxT =
                Number.isFinite(a.duration) && a.duration > 0
                    ? Math.max(0, a.duration - 0.5)
                    : resumeAt;
            a.currentTime = Math.min(resumeAt, maxT);
        } else {
            a.currentTime = 0;
        }
        if (id !== reqId.current || signal.aborted) return;
        await a.play();
    };

    // refetch a fresh stream URL with automatic retries + backoff, resuming from the same spot
    const refetchStream = async (
        id: number,
        resumeAt: number,
        existingSignal?: AbortSignal,
        statusLabel = "Retrying…"
    ) => {
        const a = audioRef.current;
        const currentTrack = trackRef.current;
        if (!a || !currentTrack || id !== reqId.current) return;
        if (recoveringId.current === id) return;

        recoveringId.current = id;
        const signal = existingSignal ?? resetAbort();
        setError(statusLabel);

        try {
            for (const delay of RETRY_DELAYS_MS) {
                if (id !== reqId.current || signal.aborted) return;
                try {
                    if (delay > 0) setError("Retrying…");
                    await sleep(delay, signal);
                    const { url } = await getStream(currentTrack.id, true, signal);
                    if (id !== reqId.current || signal.aborted) return;
                    await loadAndPlay(a, url, resumeAt, id, signal);
                    if (id === reqId.current) setError(null);
                    return;
                } catch (err) {
                    if (
                        id !== reqId.current ||
                        signal.aborted ||
                        (err as Error)?.name === "AbortError"
                    ) {
                        return;
                    }
                }
            }
            if (id === reqId.current) setError("Playback failed");
        } finally {
            if (recoveringId.current === id) recoveringId.current = null;
        }
    };

    // run any queue call that returns a streamUrl, then play it (auto-refetching if playback fails)
    const startPlayback = async (task: () => Promise<QueueResponse>) => {
        const id = ++reqId.current;
        const signal = resetAbort();
        lastTimeRef.current = 0;
        setError(null);

        for (let attempt = 0; attempt <= RETRY_DELAYS_MS.length; attempt++) {
            if (id !== reqId.current || signal.aborted) return;
            try {
                if (attempt > 0) {
                    setError("Retrying…");
                    await sleep(RETRY_DELAYS_MS[attempt - 1], signal);
                }
                const { streamUrl, ...state } = await task();
                if (id !== reqId.current || signal.aborted) return;

                trackRef.current = state.currentItem;
                setQueue(state);
                setTime({ cur: 0, dur: 0 });

                const a = audioRef.current!;
                if (!streamUrl) {
                    // queue finished (repeat off): stop cleanly
                    a.pause();
                    a.removeAttribute("src");
                    a.load();
                    return;
                }

                try {
                    await loadAndPlay(a, streamUrl, 0, id, signal);
                    if (id === reqId.current) setError(null);
                } catch (playErr) {
                    if (id !== reqId.current || signal.aborted) return;
                    if ((playErr as Error)?.name === "AbortError") return;
                    // stream URL failed to load/play -> automatically refetch fresh URL
                    await refetchStream(id, 0, signal);
                }
                return;
            } catch (err) {
                if (id !== reqId.current || signal.aborted) return;
                if ((err as Error)?.name === "AbortError") return;

                // Backend 502 means the queue already updated, only yt-dlp stream extraction failed.
                // Sync the queue state and refetch the stream without re-invoking next/prev.
                if (err instanceof ApiError && err.status === 502) {
                    try {
                        const latest = await getQueue(signal);
                        if (id !== reqId.current || signal.aborted) return;
                        trackRef.current = latest.currentItem;
                        setQueue(latest);
                        setTime({ cur: 0, dur: 0 });
                        if (latest.currentItem) {
                            await refetchStream(id, 0, signal);
                            return;
                        }
                    } catch {
                        if (id !== reqId.current || signal.aborted) return;
                    }
                }

                if (attempt === RETRY_DELAYS_MS.length) {
                    if (id === reqId.current) setError("Couldn't load track");
                    return;
                }
            }
        }
    };

    // restore last played track & queue when the app opens (waits briefly if backend is still booting)
    useEffect(() => {
        const ctrl = new AbortController();
        const restoreLastQueue = async () => {
            for (let attempt = 0; attempt < 30; attempt++) {
                if (ctrl.signal.aborted || reqId.current !== 0) return;
                try {
                    const state = await getQueue(ctrl.signal);
                    if (ctrl.signal.aborted || reqId.current !== 0) return;
                    trackRef.current = state.currentItem;
                    setQueue(state);
                    setTime({ cur: 0, dur: state.currentItem?.duration ?? 0 });
                    return;
                } catch {
                    if (ctrl.signal.aborted || reqId.current !== 0) return;
                    try {
                        await sleep(500, ctrl.signal);
                    } catch {
                        return;
                    }
                }
            }
        };
        void restoreLastQueue();
        return () => ctrl.abort();
    }, []);

    // track picked in the search window -> fresh queue + related songs
    useEffect(() => {
        const unlisten = listen<Track>("track:play", (e) => {
            startPlayback(() => queuePlay(e.payload, { autofill: true }));
        });
        return () => {
            unlisten.then((f) => f());
        };
    }, []);

    // automatically recover if playback failed while offline and connection returns
    useEffect(() => {
        const onOnline = () => {
            if (trackRef.current && error) {
                void refetchStream(reqId.current, lastTimeRef.current);
            }
        };
        window.addEventListener("online", onOnline);
        return () => window.removeEventListener("online", onOnline);
    }, [error]);

    useEffect(() => {
        return () => {
            abortRef.current?.abort();
        };
    }, []);

    useEffect(() => {
        if (audioRef.current) audioRef.current.volume = volume;
        localStorage.setItem("vol", String(volume));
    }, [volume]);

    // stream failed mid-playback (e.g. expired URL / network drop) -> refetch automatically
    const onError = () => {
        const a = audioRef.current;
        if (!a || !a.getAttribute("src")) return; // ignore the error from clearing src
        const id = reqId.current;
        if (recoveringId.current === id) return;
        const resumeAt = a.currentTime > 0 ? a.currentTime : lastTimeRef.current;
        void refetchStream(id, resumeAt);
    };

    const next = () => startPlayback(() => queueNext());

    const prev = () => {
        const a = audioRef.current;
        if (a && a.currentTime > 3) {
            a.currentTime = 0; // past 3s: restart instead of going back
            return;
        }
        startPlayback(() => queuePrev());
    };

    const toggle = () => {
        const a = audioRef.current;
        if (!a) return;
        if (!track) return void next(); // stopped at the end of the queue -> start it again
        if (error || a.error || !a.getAttribute("src")) {
            const label = !error && !a.error && !a.getAttribute("src") ? "Loading…" : "Retrying…";
            void refetchStream(reqId.current, lastTimeRef.current, undefined, label);
            return;
        }
        if (a.paused) {
            a.play().catch(() => {
                void refetchStream(reqId.current, a.currentTime || lastTimeRef.current);
            });
        } else {
            a.pause();
        }
    };

    const seekFromClick = (e: React.MouseEvent<HTMLDivElement>) => {
        const a = audioRef.current;
        if (!a || !time.dur) return;
        const r = e.currentTarget.getBoundingClientRect();
        const target = ((e.clientX - r.left) / r.width) * time.dur;
        lastTimeRef.current = target;
        if (a.getAttribute("src")) {
            a.currentTime = target;
        } else {
            setTime((t) => ({ ...t, cur: target }));
        }
    };

    // scroll over the card to change volume
    const onWheel = (e: React.WheelEvent) => {
        setVolume((v) => Math.min(1, Math.max(0, v + (e.deltaY < 0 ? 0.05 : -0.05))));
    };

    const pct = time.dur ? (time.cur / time.dur) * 100 : 0;

    return (
        <div data-tauri-drag-region onWheel={onWheel} className="h-full select-none">
        {/* outer frame: blurred, tinted copy of the art */}
        <div
            data-tauri-drag-region
            className="relative h-full overflow-hidden rounded-[30px] bg-neutral-900/30 p-2.5 shadow-2xl"
            onMouseEnter={() => setHovered(true)}
            onMouseLeave={() => setHovered(false)}
        >
            {track?.thumbnail && (
            <img
                src={track.thumbnail}
                className="pointer-events-none absolute inset-0 h-full w-full scale-150 object-cover opacity-70 blur-2xl"
            />
            )}
            <div className="pointer-events-none absolute inset-0 bg-black/30" />

            {/* inner card */}
            <div
            data-tauri-drag-region
            className="relative h-full overflow-hidden rounded-[30px] bg-neutral-800"
            >
                {track?.thumbnail && (
                    <img
                    src={track.thumbnail}
                    className="pointer-events-none absolute inset-0 h-full w-full object-cover"
                    />
                )}
                {/* readability gradients */}
                <div
                className={`pointer-events-none absolute inset-0 bg-black/40 transition-opacity duration-150 ease-in-out ${
                    hovered ? "opacity-100" : "opacity-0"
                }`}
                />
                <div className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-linear-to-t from-black/70 to-transparent" />


                {/* bottom: progress + controls */}
                <div data-tauri-drag-region className="absolute h-full inset-x-2 -bottom-2 flex flex-col justify-end gap-0.5">
                    {hovered ? 
                        (
                        <>
                        <div className="min-w-0 leading-tight px-2">
                            <Marquee className="text-xs font-semibold text-white">
                                {track?.title ?? "Nothing playing"}
                            </Marquee>
                            <Marquee className="text-[8px] text-white/70">
                                {error ?? track?.artist ?? "Press Ctrl+Shift+M to search"}
                            </Marquee>
                        </div>
                        <div data-tauri-drag-region className="flex items-center justify-center my-auto gap-3">
                            <button onClick={prev} className={`${glass} h-8 w-8`}>
                                <SkipBack size={10} fill="currentColor" />
                            </button>
                            <button onClick={toggle} className={`${glass} h-10 w-10 cursor-pointer`}>
                                {playing ? (
                                <Pause size={18} fill="currentColor" />
                                ) : (
                                <Play size={18} fill="currentColor" />
                                )}
                            </button>
                            <button onClick={next} className={`${glass} h-8 w-8`}>
                                <SkipForward size={10} fill="currentColor" />
                            </button>
                        </div>
                        </>
                        )
                        :
                        (
                        <div className="min-w-0 leading-tight">
                            <Marquee className="text-sm font-semibold text-white">
                                {track?.title ?? "Nothing playing"}
                            </Marquee>
                            <Marquee className="text-[10px] text-white/70">
                                {error ?? track?.artist ?? "Press Ctrl+Shift+M to search"}
                            </Marquee>
                        </div>
                        )
                    }
                    <div>
                        {hovered &&
                            <div className="pointer-events-none flex justify-between px-1 text-[10px] font-small text-white/80">
                                <span>{fmt(time.cur)}</span>
                                <span>-{fmt(Math.max(0, time.dur - time.cur))}</span>
                            </div>
                        }

                        <div onClick={seekFromClick} className="cursor-pointer py-1 px-1">
                            <div className="h-[10px] w-full overflow-hidden bg-white/30">
                                <div className="h-full bg-green-500" style={{ width: `${pct}%` }} />
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <audio
            ref={audioRef}
            onPlay={() => setPlaying(true)}
            onPlaying={() => setError(null)}
            onPause={() => setPlaying(false)}
            onEnded={next} // auto-advance via POST /queue/next
            onTimeUpdate={(e) => {
                const cur = e.currentTarget.currentTime;
                if (cur > 0) lastTimeRef.current = cur;
                setTime({ cur, dur: e.currentTarget.duration || 0 });
            }}
            onError={onError}
            />
        </div>
        </div>
    );
}