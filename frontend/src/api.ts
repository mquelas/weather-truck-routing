import { fetchForecast, timezoneAt } from "./forecast";
import { resolvePlace } from "./places";
import type { Plan, PlanRequest, Trip } from "./types";

async function post<T>(url: string, body: unknown, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  }).catch((error) => {
    if (signal.aborted) throw error;
    throw new Error("The server cannot be reached. Check your connection and try again.");
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    throw new Error(result?.error ?? "Something went wrong on the server. Please try again.");
  }
  return result as T;
}

/** The server finds the routes, the browser fetches their forecast, the server rates the risk. */
export async function createPlan(request: PlanRequest, signal: AbortSignal): Promise<Plan> {
  const [origin, destination] = await Promise.all([
    resolvePlace(request.origin, signal),
    resolvePlace(request.destination, signal),
  ]);
  const timezone = await timezoneAt(origin.lat, origin.lon, signal);
  const trip = await post<Trip>("/api/trip", { ...request, origin, destination, timezone }, signal);
  const hourly = await fetchForecast(trip, signal);
  // Every point has the same timestamps, so send them once.
  const time = hourly[0].time;
  const values = hourly.map(({ time: _, ...fields }) => fields);
  return post<Plan>("/api/plan", { trip_id: trip.trip_id, time, hourly: values }, signal);
}
