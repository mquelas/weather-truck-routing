import type { Checkpoint, Route } from "./types";

type Point = [number, number];

function distance([lat1, lon1]: Point, [lat2, lon2]: Point): number {
  const x = (lon2 - lon1) * Math.cos((((lat1 + lat2) / 2) * Math.PI) / 180);
  return Math.hypot(x, lat2 - lat1);
}

const between = (a: Point, b: Point, t: number): Point => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];

/** Cut the route halfway between checkpoints, so each piece takes the risk of its checkpoint. */
export function riskSegments(route: Pick<Route, "geometry" | "distance_mi" | "checkpoints">) {
  const { geometry, checkpoints } = route;
  const along = [0];
  for (let i = 1; i < geometry.length; i++) along.push(along[i - 1] + distance(geometry[i - 1], geometry[i]));
  const scale = along[along.length - 1] / route.distance_mi || 0;

  const segments: { level: number; points: Point[] }[] = [];
  let points: Point[] = [geometry[0]];
  let next = 1;
  checkpoints.forEach((checkpoint, index) => {
    const following = checkpoints[index + 1];
    if (following) {
      const end = ((checkpoint.mile + following.mile) / 2) * scale;
      while (next < geometry.length - 1 && along[next] < end) points.push(geometry[next++]);
      const span = along[next] - along[next - 1];
      points.push(between(geometry[next - 1], geometry[next], span ? (end - along[next - 1]) / span : 0));
    } else {
      points.push(...geometry.slice(next));
    }
    const last = segments[segments.length - 1];
    if (last?.level === checkpoint.level) last.points.push(...points);
    else segments.push({ level: checkpoint.level, points });
    points = [points[points.length - 1]];
  });
  return segments;
}

/** Where the truck is at a given time, from the checkpoint ETAs. */
export function truckPosition(checkpoints: Checkpoint[], time: number): Point {
  const next = checkpoints.findIndex((c) => Date.parse(c.eta) >= time);
  const target = checkpoints[next === -1 ? checkpoints.length - 1 : next];
  const previous = checkpoints[next - 1];
  if (next < 1) return [target.lat, target.lon];
  const [from, to] = [Date.parse(previous.eta), Date.parse(target.eta)];
  return between([previous.lat, previous.lon], [target.lat, target.lon], to > from ? (time - from) / (to - from) : 1);
}
