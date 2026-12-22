import { useEffect, useRef } from "react";
import { moment } from "./format";
import { LEVELS } from "./risk";
import type { Plan } from "./types";

const HOURS_PER_SECOND = 4;

interface Props {
  plan: Plan;
  hour: number;
  onHour: (hour: number) => void;
  playing: boolean;
  onPlaying: (playing: boolean) => void;
  showHeatmap: boolean;
  onShowHeatmap: (show: boolean) => void;
}

export function Timeline({ plan, hour, onHour, playing, onPlaying, showHeatmap, onShowHeatmap }: Props) {
  const limit = plan.heatmap?.hours ?? 0;
  const current = useRef(hour);
  current.current = hour;

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let previous = performance.now();
    const tick = (now: number) => {
      const next = current.current + ((now - previous) / 1000) * HOURS_PER_SECOND;
      previous = now;
      onHour(Math.min(limit, next));
      if (next >= limit) onPlaying(false);
      else frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, limit, onHour, onPlaying]);

  if (!plan.heatmap) return null;
  const time = new Date(Date.parse(plan.departure) + hour * 3_600_000);
  const label = `${moment(time, plan.timezone)}, ${Math.round(hour)} h after departure`;

  return (
    <div className="timeline">
      <div className="timeline-row">
        <button
          type="button"
          onClick={() => {
            if (!playing && hour >= limit) onHour(0);
            onPlaying(!playing);
          }}
        >
          {playing ? "Pause" : "Play"}
        </button>
        <output htmlFor="hour">{label}</output>
        <label className="toggle">
          <input type="checkbox" checked={showHeatmap} onChange={(e) => onShowHeatmap(e.target.checked)} />
          Weather heatmap
        </label>
      </div>
      <input
        id="hour"
        type="range"
        min={0}
        max={limit}
        step="any"
        value={hour}
        aria-label="Forecast hour"
        aria-valuetext={label}
        onChange={(e) => {
          onPlaying(false);
          onHour(Number(e.target.value));
        }}
        onKeyDown={(e) => {
          const move = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
          if (!move) return;
          e.preventDefault();
          onPlaying(false);
          onHour(Math.max(0, Math.min(limit, Math.round(hour) + move)));
        }}
      />
      <div className="ticks" aria-hidden="true">
        {[0, 12, 24, 36, 48].filter((h) => h <= limit).map((h) => (
          <span key={h} style={{ left: `${(h / limit) * 100}%` }}>{h} h</span>
        ))}
      </div>
      <ul className="legend" aria-label="Risk levels">
        {LEVELS.map((l) => (
          <li key={l.name}><span className="dot" style={{ background: l.color }} />{l.label}</li>
        ))}
      </ul>
    </div>
  );
}
