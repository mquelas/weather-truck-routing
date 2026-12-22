export function duration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`;
}

export function moment(date: Date | string, timezone: string): string {
  return new Date(date).toLocaleString("en-US", {
    timeZone: timezone,
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function zoneName(date: string, timezone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: timezone, timeZoneName: "short" }).formatToParts(new Date(date));
  return parts.find((p) => p.type === "timeZoneName")?.value ?? timezone;
}

export const miles = (value: number) => `${Math.round(value).toLocaleString("en-US")} mi`;

/** Rounds down, so a shown 0.50 in/hr or 35 mph is never next to a level that starts there. */
export const shown = (value: number, digits: number) => (Math.floor(value * 10 ** digits + 1e-9) / 10 ** digits).toFixed(digits);
