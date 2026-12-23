export interface Place {
  label: string;
  lat: number;
  lon: number;
}

/** What the form holds: a picked place, or just the typed text. */
export type PlaceDraft = Place | { label: string };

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
  origin: Place;
  destination: Place;
  departure: string;
  timezone: string;
  load_lb: number;
  interval_mi: number;
  recommendation: { route_id: number; drivable: boolean; title: string; detail: string };
  routes: Route[];
  heatmap: Heatmap;
  warnings: string[];
}

export interface PlanRequest {
  origin: PlaceDraft;
  destination: PlaceDraft;
  departure: string;
  load_lb: number;
  interval_mi: number;
}

/** Routes found by the server, and the forecasts it needs to rate them. */
export interface Trip {
  trip_id: string;
  points: [number, number][];
  start_date: string;
  end_date: string;
}

export type Hourly = Record<string, (number | null)[]>;
