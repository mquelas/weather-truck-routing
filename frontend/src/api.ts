import type { Place, Plan, PlanRequest } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("The server cannot be reached. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok || body === null) {
    throw new Error(body?.error ?? "Something went wrong on the server. Please try again.");
  }
  return body as T;
}

export const searchPlaces = (query: string, signal: AbortSignal) =>
  request<Required<Place>[]>(`/api/places?q=${encodeURIComponent(query)}`, { signal });

export const createPlan = (plan: PlanRequest, signal: AbortSignal) =>
  request<Plan>("/api/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(plan),
    signal,
  });
