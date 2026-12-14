import { useEffect, useRef, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { emit } from "@tauri-apps/api/event";
import { searchTracks, fmt, Track } from "../services/api";

export default function SearchWindow() {
    const win = getCurrentWindow();
    const inputRef = useRef<HTMLInputElement>(null);
    const [query, setQuery] = useState("");
    const [results, setResults] = useState<Track[]>([]);
    const [active, setActive] = useState(0);
    const [loading, setLoading] = useState(false);

    // focus input when shown, hide when focus is lost
    useEffect(() => {
        const unlisten = win.onFocusChanged(({ payload: focused }) => {
        if (focused) {
            setQuery("");
            setResults([]);
            setActive(0);
            requestAnimationFrame(() => inputRef.current?.focus());
        } else {
            win.hide();
        }
        });
        return () => {
        unlisten.then((f) => f());
        };
    }, []);

    // debounced search, cancels stale requests
    useEffect(() => {
        const q = query.trim();
        if (!q) {
        setResults([]);
        return;
        }
        const ctrl = new AbortController();
        const t = setTimeout(async () => {
        setLoading(true);
        try {
            const r = await searchTracks(q, ctrl.signal);
            setResults(r);
            setActive(0);
        } catch (e) {
            if ((e as Error).name !== "AbortError") console.error(e);
        } finally {
            setLoading(false);
        }
        }, 250);
        return () => {
        clearTimeout(t);
        ctrl.abort();
        };
    }, [query]);

    const choose = async (t: Track) => {
        await emit("track:play", t);
        await win.hide();
    };

    const onKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === "ArrowDown") {
        e.preventDefault();
        setActive((i) => Math.min(i + 1, results.length - 1));
        } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActive((i) => Math.max(i - 1, 0));
        } else if (e.key === "Enter" && results[active]) {
        choose(results[active]);
        } else if (e.key === "Escape") {
        win.hide();
        }
    };

    return (
        <div className="p-2">
        <div className="overflow-hidden rounded-2xl border border-white/10 bg-neutral-900/95 text-white shadow-2xl">
            <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Search songs…"
            className="w-full bg-transparent px-4 py-3 text-lg outline-none"
            />
            {loading && <div className="px-4 pb-2 text-xs text-white/40">Searching…</div>}
            {results.length > 0 && (
            <ul className="max-h-[340px] overflow-y-auto border-t border-white/10">
                {results.map((t, i) => (
                <li
                    key={t.id}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => choose(t)}
                    className={`flex cursor-pointer items-center gap-3 px-3 py-2 ${
                    i === active ? "bg-white/10" : ""
                    }`}
                >
                    <img
                    src={t.thumbnail ?? ""}
                    className="h-10 w-10 rounded object-cover bg-white/10"
                    />
                    <div className="min-w-0">
                    <div className="truncate">{t.title}</div>
                    <div className="truncate text-sm text-white/60">{t.artist}</div>
                    </div>
                    <span className="ml-auto text-xs text-white/40">{fmt(t.duration)}</span>
                </li>
                ))}
            </ul>
            )}
        </div>
        </div>
    );
}