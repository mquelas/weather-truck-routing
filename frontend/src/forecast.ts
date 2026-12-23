import type { Hourly, Trip } from "./types";

// The browser asks Open-Meteo directly: its free tier is counted per IP address, and cloud hosts
// share theirs with other apps that use it up.
const URL = "https://api.open-meteo.com/v1/forecast";
const FIELDS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall";
const BATCH_SIZE = 100;
const CACHE_MS = 15 * 60_000;
const RETRY_MS = [1500, 3000];

const cache = new Map<string, { expires: number; hourly: Hourly }>();

async function get(params: Record<string, string>, signal: AbortSignal) {
  for (let attempt = 0; ; attempt++) {
    const response = await fetch(`${URL}?${new URLSearchParams(params)}`, { signal }).catch((error) => {
      if (signal.aborted) throw error;
      return null;
    });
    if (response?.ok) return response.json();
    if (response?.status !== 429) throw new Error("The weather service did not respond. Please try again.");
    if (attempt === RETRY_MS.length) throw new Error("The weather service is rate limited. Wait a minute and try again.");
    await new Promise((resolve) => setTimeout(resolve, RETRY_MS[attempt]));
    signal.throwIfAborted();
  }
}

export async function timezoneAt(lat: number, lon: number, signal: AbortSignal): Promise<string> {
  const params = { latitude: lat.toFixed(3), longitude: lon.toFixed(3), timezone: "auto", forecast_days: "1" };
  return (await get(params, signal)).timezone;
}

/** One hourly forecast per point of the trip, in the same order. Recent ones are reused. */
export async function fetchForecast(trip: Trip, signal: AbortSignal): Promise<Hourly[]> {
  const key = (point: [number, number]) => `${point}:${trip.start_date}:${trip.end_date}`;
  const now = Date.now();
  for (const [k, entry] of cache) if (entry.expires < now) cache.delete(k);

  const found = new Map<string, Hourly>();
  for (const point of trip.points) {
    const entry = cache.get(key(point));
    if (entry) found.set(key(point), entry.hourly);
  }
  const missing = trip.points.filter((point) => !found.has(key(point)));
  const batches: [number, number][][] = [];
  for (let i = 0; i < missing.length; i += BATCH_SIZE) batches.push(missing.slice(i, i + BATCH_SIZE));

  await Promise.all(
    batches.map(async (batch) => {
      const data = await get(
        {
          latitude: batch.map((p) => p[0]).join(),
          longitude: batch.map((p) => p[1]).join(),
          hourly: FIELDS,
          wind_speed_unit: "mph",
          precipitation_unit: "inch",
          timeformat: "unixtime",
          timezone: "GMT",
          start_date: trip.start_date,
          end_date: trip.end_date,
        },
        signal,
      );
      // A single location comes back as an object instead of a list.
      [data].flat().forEach(({ hourly }: { hourly: Hourly }, i: number) => {
        found.set(key(batch[i]), hourly);
        cache.set(key(batch[i]), { expires: now + CACHE_MS, hourly });
      });
    }),
  );
  return trip.points.map((point) => found.get(key(point))!);
}
