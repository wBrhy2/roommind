import { describe, expect, it } from "vitest";
import { entityReportAgeSeconds, lastSeenAgeSeconds } from "./report-age";
import type { HassEntity } from "../types";

const NOW = Date.UTC(2026, 11, 4, 12, 0, 0); // ms, fixed clock

describe("lastSeenAgeSeconds", () => {
  it("reads epoch seconds", () => {
    expect(lastSeenAgeSeconds(NOW / 1000 - 120, NOW)).toBeCloseTo(120, 6);
  });
  it("reads epoch milliseconds", () => {
    expect(lastSeenAgeSeconds(NOW - 60_000, NOW)).toBeCloseTo(60, 6);
  });
  it("reads ISO with offset", () => {
    expect(lastSeenAgeSeconds("2026-12-04T11:00:00+00:00", NOW)).toBeCloseTo(3600, 6);
    expect(lastSeenAgeSeconds("2026-12-04T11:00:00Z", NOW)).toBeCloseTo(3600, 6);
  });
  it("clamps a future stamp to fresh", () => {
    expect(lastSeenAgeSeconds(NOW / 1000 + 3600 * 5, NOW)).toBe(0); // naive-UTC zone mismatch
  });
  it("ignores junk", () => {
    expect(lastSeenAgeSeconds(undefined, NOW)).toBeNull();
    expect(lastSeenAgeSeconds("", NOW)).toBeNull();
    expect(lastSeenAgeSeconds("not a date", NOW)).toBeNull();
    expect(lastSeenAgeSeconds(true, NOW)).toBeNull();
  });
});

describe("entityReportAgeSeconds", () => {
  const state = (over: Partial<HassEntity>): HassEntity =>
    ({
      entity_id: "sensor.x",
      state: "18.7",
      attributes: {},
      last_updated: new Date(NOW - 5000).toISOString(),
      ...over,
    }) as HassEntity;

  it("prefers last_seen over the bus stamps", () => {
    const replayed = state({
      attributes: { last_seen: NOW / 1000 - 5 * 86400 }, // device dead 5 days
      last_updated: new Date(NOW).toISOString(), // replayed just now
      last_reported: new Date(NOW).toISOString(),
    });
    expect(entityReportAgeSeconds(replayed, NOW)).toBeCloseTo(5 * 86400, 0);
  });
  it("falls back to last_reported", () => {
    const s = state({ last_reported: new Date(NOW - 90_000).toISOString() });
    expect(entityReportAgeSeconds(s, NOW)).toBeCloseTo(90, 3);
  });
  it("falls back to last_updated", () => {
    expect(entityReportAgeSeconds(state({}), NOW)).toBeCloseTo(5, 3);
  });
  it("returns null without state", () => {
    expect(entityReportAgeSeconds(undefined, NOW)).toBeNull();
  });
});
