import { useEffect, useRef, useState } from "react";
import { listen } from "@tauri-apps/api/event";
import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import {
    fmt,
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

export default function Card() {
    const audioRef = useRef<HTMLAudioElement>(null);
    const reqId = useRef(0); // latest queue request wins; older responses are ignored
    const retried = useRef(false);

    const [hovered, setHovered] = useState(false);

    const [queue, setQueue] = useState<QueueState | null>(null);
    const [playing, setPlaying] = useState(false);
    const [time, setTime] = useState({ cur: 0, dur: 0 });
    const [error, setError] = useState<string | null>(null);
    const [volume, setVolume] = useState(() => Number(localStorage.getItem("vol") ?? 0.8));

    const track = queue?.currentItem ?? null;

    // run any queue call that returns a streamUrl, then play it
    const startPlayback = async (task: () => Promise<QueueResponse>) => {
        const id = ++reqId.current;
        retried.current = false;
        setError(null);
        try {
            const { streamUrl, ...state } = await task();
            if (id !== reqId.current) return; // a newer request already took over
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
            a.src = streamUrl;
            a.currentTime = 0;
            await a.play();
        } catch {
            if (id === reqId.current) setError("Couldn't load track");
        }
    };

    // track picked in the search window -> fresh queue + related songs
    useEffect(() => {
        const unlisten = listen<Track>("track:play", (e) => {
            startPlayback(() => queuePlay(e.payload, { autofill: true }));
        });
        return () => {
            unlisten.then((f) => f());
        };
    }, []);

    useEffect(() => {
        if (audioRef.current) audioRef.current.volume = volume;
        localStorage.setItem("vol", String(volume));
    }, [volume]);

    // cached stream URL failed -> refetch once with cache bypass, resume from same spot
    const onError = async () => {
        const a = audioRef.current;
        if (!a || !a.getAttribute("src")) return; // ignore the error from clearing src
        if (!track || retried.current) return setError("Playback failed");
        retried.current = true;
        const id = reqId.current;
        try {
            const { url } = await getStream(track.id, true);
            if (id !== reqId.current) return;
            const resumeAt = a.currentTime;
            a.src = url;
            a.currentTime = resumeAt;
            await a.play();
        } catch {
            setError("Playback failed");
        }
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
        a.paused ? a.play() : a.pause();
    };

    const seekFromClick = (e: React.MouseEvent<HTMLDivElement>) => {
        const a = audioRef.current;
        if (!a || !time.dur) return;
        const r = e.currentTarget.getBoundingClientRect();
        a.currentTime = ((e.clientX - r.left) / r.width) * time.dur;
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
            onPause={() => setPlaying(false)}
            onEnded={next} // auto-advance via POST /queue/next
            onTimeUpdate={(e) =>
                setTime({ cur: e.currentTarget.currentTime, dur: e.currentTarget.duration || 0 })
            }
            onError={onError}
            />
        </div>
        </div>
    );
}