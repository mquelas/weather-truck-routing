import type { LevelName } from "./types";

export const LEVELS: { name: LevelName; label: string; color: string }[] = [
  { name: "low", label: "Low", color: "#2f9565" },
  { name: "moderate", label: "Moderate", color: "#e0b01e" },
  { name: "high", label: "High", color: "#ec7a1c" },
  { name: "severe", label: "Severe", color: "#cf2b2b" },
  { name: "no_travel", label: "No Travel", color: "#5a1a70" },
];

const rgb = LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)));
const OPACITY = [0.22, 0.5, 0.62, 0.7, 0.76];

/** Heatmap colour for a continuous 0-4 severity, as [r, g, b, alpha 0-1]. */
export function severityColor(severity: number): [number, number, number, number] {
  const clamped = Math.max(0, Math.min(4, severity));
  const low = Math.min(3, Math.floor(clamped));
  const t = clamped - low;
  const mix = (a: number, b: number) => a + (b - a) * t;
  const [from, to] = [rgb[low], rgb[low + 1]];
  return [mix(from[0], to[0]), mix(from[1], to[1]), mix(from[2], to[2]), mix(OPACITY[low], OPACITY[low + 1])];
}
