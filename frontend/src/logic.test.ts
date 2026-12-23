import { describe, expect, it } from "vitest";
import { duration, shown } from "./format";
import { riskSegments, truckPosition } from "./geometry";
import { toPlaces } from "./places";
import { severityColor } from "./risk";
import type { Checkpoint } from "./types";

const checkpoint = (mile: number, level: number, lon: number, eta: string) => ({ mile, level, lat: 0, lon, eta }) as Checkpoint;
const checkpoints = [
  checkpoint(0, 0, 0, "2026-01-01T00:00:00Z"),
  checkpoint(50, 2, 5, "2026-01-01T01:00:00Z"),
  checkpoint(100, 2, 10, "2026-01-01T02:00:00Z"),
];

describe("riskSegments", () => {
  it("cuts halfway between checkpoints and merges equal levels", () => {
    const segments = riskSegments({ geometry: [[0, 0], [0, 10]], distance_mi: 100, checkpoints });
    expect(segments.map((s) => s.level)).toEqual([0, 2]);
    expect(segments[0].points.at(-1)).toEqual([0, 2.5]);
    expect(segments[1].points.at(-1)).toEqual([0, 10]);
  });
});

describe("truckPosition", () => {
  const at = (time: string) => truckPosition(checkpoints, Date.parse(time));
  it("interpolates between ETAs and stays at the ends", () => {
    expect(at("2025-12-31T00:00:00Z")).toEqual([0, 0]);
    expect(at("2026-01-01T01:30:00Z")).toEqual([0, 7.5]);
    expect(at("2026-01-02T00:00:00Z")).toEqual([0, 10]);
  });
});

it("formats durations without rounding to 60 minutes", () => {
  expect(duration(3599)).toBe("1 h 00 min");
  expect(duration(120)).toBe("2 min");
});

it("clamps heatmap colours", () => {
  expect(severityColor(9)).toEqual(severityColor(4));
});

describe("shown", () => {
  it("rounds weather values down so they never reach the next risk band", () => {
    expect(shown(0.496, 2)).toBe("0.49");
    expect(shown(34.6, 0)).toBe("34");
    expect(shown(0.29, 2)).toBe("0.29");
    expect(shown(0.5, 2)).toBe("0.50");
  });
});

it("labels places without gaps or repeats", () => {
  const feature = (properties: object) => ({ properties, geometry: { coordinates: [-96.8, 32.8] } }) as Parameters<typeof toPlaces>[0][0];
  const dallas = feature({ name: "Dallas", state: "Texas", country: "United States" });
  const street = feature({ housenumber: "1", street: "Main St", city: "Dallas", state: "Texas" });
  expect(toPlaces([dallas, dallas, street])).toEqual([
    { label: "Dallas, Texas, United States", lat: 32.8, lon: -96.8 },
    { label: "1 Main St, Dallas, Texas", lat: 32.8, lon: -96.8 },
  ]);
});
