import { useCallback, useRef, useState } from "react";
import { createPlan } from "./api";
import { MapView } from "./MapView";
import { Results } from "./Results";
import { Timeline } from "./Timeline";
import { TripForm } from "./TripForm";
import type { Checkpoint, Plan, PlanRequest } from "./types";

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [selected, setSelected] = useState(0);
  const [focus, setFocus] = useState<Checkpoint | null>(null);
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController>(null);

  const select = useCallback((id: number) => {
    setSelected(id);
    setFocus(null);
  }, []);

  const submit = async (request: PlanRequest) => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    setPlaying(false);
    try {
      const result = await createPlan(request, controller.signal);
      select(result.recommendation.route_id);
      setHour(0);
      setPlan(result);
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message);
    } finally {
      if (pending.current === controller) setBusy(false);
    }
  };

  return (
    <div className="app">
      <aside>
        <header>
          <h1>Weather-Aware Truck Routing</h1>
        </header>
        <TripForm busy={busy} onSubmit={submit} />
        {error && <p className="error" role="alert">{error}</p>}
        {busy && <p className="status" role="status">Finding truck routes and the forecast at each checkpoint. Long trips can take up to a minute.</p>}
        {plan && !busy && <Results plan={plan} selected={selected} onSelect={select} onFocus={setFocus} />}
      </aside>
      <main>
        <MapView plan={plan} selected={selected} onSelect={select} hour={hour} showHeatmap={showHeatmap} focus={focus} />
        {plan && (
          <Timeline
            plan={plan}
            hour={hour}
            onHour={setHour}
            playing={playing}
            onPlaying={setPlaying}
            showHeatmap={showHeatmap}
            onShowHeatmap={setShowHeatmap}
          />
        )}
      </main>
    </div>
  );
}
