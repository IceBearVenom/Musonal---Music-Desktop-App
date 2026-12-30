import { useEffect, useRef } from "react";

interface BeatVisualizerProps {
    audioRef: React.RefObject<HTMLAudioElement | null>;
    isPlaying: boolean;
    barCount?: number;
}

export function BeatVisualizer({
    audioRef,
    isPlaying,
    barCount = 48,
}: BeatVisualizerProps) {
    const canvasRef = useRef<HTMLCanvasElement | null>(null);
    const audioCtxRef = useRef<AudioContext | null>(null);
    const analyserRef = useRef<AnalyserNode | null>(null);

    // One-time audio graph setup
    useEffect(() => {
        const audio = audioRef.current;
        if (!audio || analyserRef.current) return;

        const ctx = new AudioContext();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        analyser.smoothingTimeConstant = 0.78;

        ctx.createMediaElementSource(audio).connect(analyser);
        analyser.connect(ctx.destination);

        audioCtxRef.current = ctx;
        analyserRef.current = analyser;
    }, [audioRef]);

    // Draw loop, runs only while playing
    useEffect(() => {
        const canvas = canvasRef.current;
        const analyser = analyserRef.current;
        const ctx = canvas?.getContext("2d");
        if (!isPlaying || !canvas || !analyser || !ctx) return;

        audioCtxRef.current?.resume();

        const data = new Uint8Array(analyser.frequencyBinCount);
        const usableBins = Math.floor(data.length * 0.7); // skip dead high end
        const gap = 3;
        const barWidth = (canvas.width - gap * (barCount - 1)) / barCount;
        let id: number;

        const render = () => {
        id = requestAnimationFrame(render);
        analyser.getByteFrequencyData(data);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = "#22c55e";

        for (let i = 0; i < barCount; i++) {
            const value = data[Math.floor((i / barCount) * usableBins)] || 0;
            const h = (value / 255) * canvas.height;
            ctx.fillRect(i * (barWidth + gap), canvas.height - h, barWidth, h);
        }
        };

        render();
        return () => cancelAnimationFrame(id);
    }, [isPlaying, barCount]);

    return (
        <canvas
        ref={canvasRef}
        width={360}
        height={96}
        className="h-24 w-full rounded-lg bg-black/90"
        />
    );
}