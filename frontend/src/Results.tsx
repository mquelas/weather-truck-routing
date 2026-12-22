import { duration, miles, moment, shown, zoneName } from "./format";
import { LEVELS } from "./risk";
import type { Checkpoint, Plan, Route } from "./types";

function RiskBar({ route }: { route: Route }) {
  const parts = LEVELS.filter((l) => route.miles_by_level[l.name] > 0);
  const text = parts.map((l) => `${miles(route.miles_by_level[l.name])} ${l.label}`).join(", ");
  return (
    <>
      <span className="risk-bar" aria-hidden="true">
        {parts.map((l) => (
          <span key={l.name} style={{ flexGrow: route.miles_by_level[l.name], background: l.color }} />
        ))}
      </span>
      <span className="risk-text">{text}</span>
    </>
  );
}

interface Props {
  plan: Plan;
  selected: number;
  onSelect: (id: number) => void;
  onFocus: (checkpoint: Checkpoint) => void;
}

export function Results({ plan, selected, onSelect, onFocus }: Props) {
  const { recommendation, timezone } = plan;
  const route = plan.routes[selected];
  const ranked = [...plan.routes].sort((a, b) => a.rank - b.rank);
  const zone = zoneName(plan.departure, timezone);

  return (
    <div className="results">
      <section className={recommendation.drivable ? "advice" : "advice stop"} aria-live="polite">
        <h2>{recommendation.title}</h2>
        <p>{recommendation.detail}</p>
      </section>
      {plan.warnings.map((warning) => (
        <p key={warning} className="warning">{warning}</p>
      ))}

      <section aria-label="Route options" className="options">
        {ranked.map((option) => (
          <button key={option.id} type="button" aria-pressed={option.id === selected} onClick={() => onSelect(option.id)}>
            <span className="option-head">
              <strong>{option.name}</strong>
              {option.id === recommendation.route_id && (
                <em>{recommendation.drivable ? "Recommended" : "Least affected"}</em>
              )}
            </span>
            <span className="option-facts">
              <span>{duration(option.duration_s)}</span>
              <span>{miles(option.distance_mi)}</span>
              <span>Average risk {option.average_risk.toFixed(1)} of 4</span>
            </span>
            <RiskBar route={option} />
          </button>
        ))}
      </section>

      <section className="checkpoints">
        <h2>Checkpoints on {route.name}</h2>
        <p>Times in {zone}, driving without rest stops.</p>
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">ETA</th>
              <th scope="col">Risk</th>
              <th scope="col">Wind</th>
              <th scope="col">Rain</th>
              <th scope="col">Snow</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => (
              <tr key={c.mile} onClick={() => onFocus({ ...c })}>
                <td>
                  <button type="button" aria-label={`Show mile ${Math.round(c.mile)} on the map`}>
                    {Math.round(c.mile)}
                  </button>
                </td>
                <td>{moment(c.eta, timezone)}</td>
                <td title={c.reasons.join(", ")}>
                  <span className="dot" style={{ background: LEVELS[c.level].color }} />
                  {LEVELS[c.level].label}
                </td>
                <td>{shown(c.wind_mph, 0)}</td>
                <td>{shown(c.rain_in_hr, 2)}</td>
                <td>{shown(c.snow_in_hr, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>Wind in mph, rain and snow in inches per hour.</p>
      </section>
    </div>
  );
}
