import { useState, type FormEvent } from "react";
import { PlaceInput } from "./PlaceInput";
import type { PlaceDraft, PlanRequest } from "./types";

const INTERVALS = [10, 25, 50];

function tomorrowMorning(): string {
  const date = new Date(Date.now() + 86_400_000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T06:00`;
}

export function TripForm({ busy, onSubmit }: { busy: boolean; onSubmit: (request: PlanRequest) => void }) {
  const [origin, setOrigin] = useState<PlaceDraft>({ label: "Chicago, Illinois, United States", lat: 41.8756, lon: -87.6244 });
  const [destination, setDestination] = useState<PlaceDraft>({ label: "Denver, Colorado, United States", lat: 39.7392, lon: -104.9849 });
  const [departure, setDeparture] = useState(tomorrowMorning);
  const [load, setLoad] = useState("35000");
  const [interval, setInterval] = useState(25);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({ origin, destination, departure, load_lb: Number(load), interval_mi: interval });
  };

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="field">
        <label htmlFor="departure">Departure, origin local time</label>
        <input id="departure" type="datetime-local" required value={departure} onChange={(e) => setDeparture(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="load">Load weight (lb)</label>
        <input id="load" type="number" required min={0} max={80000} step={1} value={load} onChange={(e) => setLoad(e.target.value)} />
      </div>
      <fieldset className="field interval">
        <legend>Check weather every</legend>
        {INTERVALS.map((value) => (
          <label key={value}>
            <input type="radio" name="interval" checked={interval === value} onChange={() => setInterval(value)} />
            <span>{value} mi</span>
          </label>
        ))}
      </fieldset>
      <button type="submit" disabled={busy}>
        {busy ? "Comparing routes…" : "Compare routes"}
      </button>
    </form>
  );
}
