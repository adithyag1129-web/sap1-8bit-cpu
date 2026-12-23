import { expect, test } from "vitest";
import { change, MEASURES, overall, percent, runTime, worse, type Version } from "./compare";

const version = (id: string, luts: number, mhz: number) => ({
  id, title: id, change: "", same_clock: { luts, flip_flops: 48 }, fastest: { mhz },
  fibonacci: { cycles: 100, cpi: 4, ns: 100000 / mhz },
}) as unknown as Version;
const base = version("baseline", 50, 200);
const luts = MEASURES[0]!, mhz = MEASURES[2]!;

test("change is measured from the baseline", () => {
  expect(change(luts, version("x", 60, 200), base)).toBeCloseTo(20);
  expect(change(luts, base, base)).toBeNull();
  expect(change(luts, base, undefined)).toBeNull();
  expect(percent(0)).toBe("same");
  expect(percent(-12.34)).toBe("−12.3%");
});

test("worse means more area or a lower clock", () => {
  expect(worse(version("x", 60, 210), base)).toEqual(["LUTs +20.0%"]);
  expect(worse(version("x", 40, 100), base)).toEqual(["Highest clock −50.0%", "Fibonacci run time +100.0%"]);
  expect(worse(version("x", 50, 200), base)).toEqual([]);
  expect(change(mhz, version("x", 50, 100), base)).toBeCloseTo(-50);
});

test("run time is cycles times the clock period", () => {
  const v = { fastest: { period_ns: 4.4 } } as unknown as Version;
  expect(runTime({ cycles: 276 }, v)).toBe(1214.4);
});

test("a higher clock count or a slower clock can make a version slower overall", () => {
  const run = (id: string, ns: number) => ({ id, fibonacci: { ns } }) as unknown as Version;
  const baseline = run("baseline", 1000);
  expect(overall(run("x", 1014), baseline)).toBe("1.4% slower overall than the baseline");
  expect(overall(run("x", 750), baseline)).toBe("25.0% faster overall than the baseline");
  expect(overall(baseline, baseline)).toBe("as fast as the baseline");
});
