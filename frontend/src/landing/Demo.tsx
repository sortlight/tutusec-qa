import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

/** A silent screen recording of a real assessment. It plays only while visible, and not at all if the visitor prefers less motion. */
export function Demo() {
  const video = useRef<HTMLVideoElement>(null);
  const stopped = useRef(false);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const v = video.current;
    if (!v || typeof IntersectionObserver === "undefined") return;
    if (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches) stopped.current = true;
    const watch = new IntersectionObserver(([e]) => { if (!e.isIntersecting) v.pause(); else if (!stopped.current) void v.play().catch(() => {}); }, { threshold: 0.35 });
    watch.observe(v);
    return () => watch.disconnect();
  }, []);
  const toggle = () => {
    const v = video.current!;
    stopped.current = !v.paused;
    if (v.paused) void v.play().catch(() => setFailed(true)); else v.pause();
  };
  return (
    <figure>
      <div className="relative overflow-hidden rounded-[22px] border border-line-strong bg-panel shadow-[0_30px_90px_-40px_rgb(229_37_15/0.55)]">
        <video ref={video} className="block aspect-[16/10] w-full" muted loop playsInline preload="metadata" poster="/demo/poster.webp" aria-label="Screen recording of an assessment from upload to report" aria-describedby="demo-steps"
          onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}>
          <source src="/demo/tutusec-demo.mp4" type="video/mp4" onError={() => setFailed(true)} />
        </video>
        <button type="button" onClick={toggle} aria-label={`${playing ? "Pause" : "Play"} demonstration`} className="absolute right-3 bottom-3 flex min-h-11 items-center gap-2 rounded-control border border-white/20 bg-black/75 px-4 text-sm text-white hover:bg-black md:right-4 md:bottom-4">
          {playing ? <Pause className="size-4" aria-hidden /> : <Play className="size-4" aria-hidden />}{playing ? "Pause" : "Play"}
        </button>
      </div>
      {failed && <p role="alert" className="mt-3 text-soft">The video could not be played in this browser.</p>}
      <figcaption id="demo-steps" className="sr-only">The recording shows a project ZIP being dropped into TutuSec QA, the detected technologies, the choice of tests, the scanners running, the list of findings, one finding with its evidence and fix, and the PDF report being downloaded. The recording has no sound.</figcaption>
    </figure>
  );
}
