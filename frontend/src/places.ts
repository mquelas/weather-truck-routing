import type { Place } from "./types";

interface Feature {
  properties: Record<"name" | "housenumber" | "street" | "city" | "state" | "country", string | undefined>;
  geometry: { coordinates: [number, number] };
}

/** "Name, street, city, state, country" without gaps or repeats. */
export function toPlaces(features: Feature[]): Place[] {
  const places = new Map<string, Place>();
  for (const { properties: p, geometry } of features) {
    const street = [p.housenumber, p.street].filter(Boolean).join(" ");
    const label = [...new Set([p.name, street, p.city, p.state, p.country].filter(Boolean))].join(", ");
    const [lon, lat] = geometry.coordinates;
    if (label && !places.has(label)) places.set(label, { label, lat, lon });
  }
  return [...places.values()];
}

/** Place search from Photon (OpenStreetMap data, allows autocomplete). */
export async function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  const params = new URLSearchParams({ q: query, limit: "5", lang: "en" });
  const response = await fetch(`https://photon.komoot.io/api/?${params}`, { signal }).catch((error) => {
    if (signal.aborted) throw error;
    return null;
  });
  if (!response?.ok) throw new Error("The place search service did not respond. Please try again.");
  return toPlaces((await response.json()).features);
}

/** Typed text without a picked suggestion resolves to the best match. */
export async function resolvePlace(typed: { label: string } | Place, signal: AbortSignal): Promise<Place> {
  if ("lat" in typed) return typed;
  const [best] = await searchPlaces(typed.label.trim(), signal);
  if (!best) throw new Error(`No place found for “${typed.label}”.`);
  return best;
}
