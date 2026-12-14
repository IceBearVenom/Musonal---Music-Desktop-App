import { ReactNode, useLayoutEffect, useRef, useState } from "react";

type Props = {
    children: ReactNode;
    className?: string;
    speed?: number; // px per second
    gap?: number; // px between the repeated copies
};

const FADE =
    "linear-gradient(to right, transparent, black 10px, black calc(100% - 10px), transparent)";

export default function Marquee({ children, className = "", speed = 35, gap = 32 }: Props) {
    const wrapRef = useRef<HTMLDivElement>(null);
    const textRef = useRef<HTMLSpanElement>(null);
    const [overflow, setOverflow] = useState(false);
    const [textW, setTextW] = useState(0);

    useLayoutEffect(() => {
        const wrap = wrapRef.current;
        const text = textRef.current;
        if (!wrap || !text) return;

        const measure = () => {
        setTextW(text.offsetWidth);
        setOverflow(text.offsetWidth > wrap.clientWidth);
        };
        measure();

        const ro = new ResizeObserver(measure);
        ro.observe(wrap);
        ro.observe(text);
        return () => ro.disconnect();
    }, [children]);

    const dist = textW + gap;

    return (
        <div
        ref={wrapRef}
        className={`overflow-hidden whitespace-nowrap ${className}`}
        style={overflow ? { maskImage: FADE, WebkitMaskImage: FADE } : undefined}
        >
        <div
            className="inline-flex"
            style={
            overflow
                ? ({
                    "--dist": `${dist}px`,
                    animation: `marquee ${dist / speed}s linear 1.5s infinite`,
                } as React.CSSProperties)
                : undefined
            }
        >
            <span ref={textRef} className="shrink-0">
            {children}
            </span>
            {overflow && (
            <span className="shrink-0" style={{ paddingLeft: gap }} aria-hidden>
                {children}
            </span>
            )}
        </div>
        </div>
    );
}