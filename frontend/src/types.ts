export interface Place {
  label: string;
  lat?: number;
  lon?: number;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  level: number;
  reasons: string[];
}

export type LevelName = "low" | "moderate" | "high" | "severe" | "no_travel";

export interface Route {
  id: number;
  name: string;
  distance_mi: number;
  duration_s: number;
  average_risk: number;
  max_level: number;
  miles_by_level: Record<LevelName, number>;
  geometry: [number, number][];
  checkpoints: Checkpoint[];
  rank: number;
}

export interface Heatmap {
  step: number;
  hours: number;
  cells: { i: number; j: number; severity: number[] }[];
}

export interface Plan {
  origin: Required<Place>;
  destination: Required<Place>;
  departure: string;
  timezone: string;
  load_lb: number;
  interval_mi: number;
  recommendation: { route_id: number; drivable: boolean; title: string; detail: string };
  routes: Route[];
  heatmap: Heatmap | null;
  warnings: string[];
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_mi: number;
}
