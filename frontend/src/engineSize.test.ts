import { describe, expect, test } from "vitest";

import {
  belowFloor, cpuCores, memBytes, memMb, sizeStatement,
} from "./engineSize";
import { ENGINE_MINIMUM } from "./fixtures";

// The configure step's engine-size statement: what the bundle carries, where
// the figure came from, and where to change it. "No location to read" and "the
// location sets nothing" must read differently. Every statement is plain prose.

describe("cpuCores", () => {
  test("whole cores and millicores", () => {
    expect(cpuCores("2")).toBe(2);
    expect(cpuCores("500m")).toBe(0.5);
    expect(cpuCores("1.5")).toBe(1.5);
  });
  test("unparseable is null, never zero", () => {
    expect(cpuCores("")).toBeNull();
    expect(cpuCores("two")).toBeNull();
    expect(cpuCores("2Gi")).toBeNull();
  });
});

describe("memMb", () => {
  test("Gi and Mi in MB", () => {
    expect(memMb("8Gi")).toBe(8192);
    expect(memMb("512Mi")).toBe(512);
    expect(memMb("4Gi")).toBe(4096);
  });
  test("unparseable is null, never zero", () => {
    expect(memMb("")).toBeNull();
    expect(memMb("8 gigs")).toBeNull();
    // A bare number would be bytes; refused rather than guessed.
    expect(memMb("8192")).toBeNull();
  });
});

describe("memBytes", () => {
  test("every suffix the generator reads, and a bare number as bytes", () => {
    expect(memBytes("8Gi")).toBe(8 * 2 ** 30);
    expect(memBytes("8G")).toBe(8e9);
    expect(memBytes("8192")).toBe(8192);
  });
  test("a CPU value or prose does not parse", () => {
    expect(memBytes("500m")).toBeNull();
    expect(memBytes("eight")).toBeNull();
  });
});

describe("belowFloor", () => {
  test("a size below the served minimum is refused, in plain prose", () => {
    const cpu = belowFloor("cpu", "1", ENGINE_MINIMUM);
    expect(cpu).toContain("below BlazeMeter's minimum of 2 CPU");
    expect(belowFloor("cpu", "1500m", ENGINE_MINIMUM)).not.toBeNull();
    const mem = belowFloor("mem", "4Gi", ENGINE_MINIMUM);
    expect(mem).toContain("minimum of 8Gi");
    // A bare number is bytes to the generator, so it is far too small.
    expect(belowFloor("mem", "8192", ENGINE_MINIMUM)).not.toBeNull();
    for (const m of [cpu, mem]) {
      expect(m).not.toMatch(/`|--|->|\*/);
    }
  });
  test("the minimum, anything larger, a blank or an unparsed value pass", () => {
    expect(belowFloor("cpu", "2", ENGINE_MINIMUM)).toBeNull();
    expect(belowFloor("cpu", "4", ENGINE_MINIMUM)).toBeNull();
    expect(belowFloor("mem", "8Gi", ENGINE_MINIMUM)).toBeNull();
    expect(belowFloor("mem", "16G", ENGINE_MINIMUM)).toBeNull();
    expect(belowFloor("mem", "", ENGINE_MINIMUM)).toBeNull();
    // The generator names a value it cannot parse.
    expect(belowFloor("mem", "lots", ENGINE_MINIMUM)).toBeNull();
  });
});

/** A statement for a manifests bundle, the default format. */
const stated = (
  cpu: string | null, mem: string | null,
  location: Parameters<typeof sizeStatement>[2], format = "manifests",
) => sizeStatement(cpu, mem, location, format, ENGINE_MINIMUM);

/** No backticks, double dashes, arrows or emphasis: it renders as text. */
const plain = (text: string) => expect(text).not.toMatch(/`|--|->|\*/);

describe("sizeStatement", () => {
  test("a location's requests above the minimum become the bundle's size", () => {
    // 16384 MB reads as 16Gi, as the generator formats it.
    const s = stated(null, null, { overrideCPU: 4, overrideMemory: 16384 });
    expect(s.kind).toBe("location");
    expect(s.cpu).toBe("4");
    expect(s.mem).toBe("16Gi");
    expect(s.text).toContain("4 CPU / 16Gi");
    expect(s.text).toContain("Location settings");
    plain(s.text);
  });

  test("an odd MB value stays in Mi rather than being rounded", () => {
    const s = stated(null, null, { overrideCPU: null, overrideMemory: 8196 });
    expect(s.mem).toBe("8196Mi");
    // The unset half falls to its own default.
    expect(s.cpu).toBe("2");
    expect(s.kind).toBe("location");
  });

  test("a request equal to the minimum sizes nothing and is not warned about",
    () => {
      const s = stated(null, null, { overrideCPU: 2, overrideMemory: 8192 });
      expect(s.kind).toBe("default");
      expect(s.text).not.toContain("below");
    });

  test("requests below the minimum are not used; manifests say crane ignores them",
    () => {
      const s = stated(null, null, { overrideCPU: 1, overrideMemory: 4096 });
      expect(s.kind).toBe("default");
      expect(s.cpu).toBe("2");
      expect(s.mem).toBe("8Gi");
      expect(s.text).toContain("CPU request of 1 and memory request of 4096 MB");
      expect(s.text).toContain("does not use it");
      expect(s.text).toContain("LIMITS");
      plain(s.text);
    });

  test("on helm, a request below the minimum becomes the engine request: raise it",
    () => {
      const s = stated(null, null, { overrideCPU: null, overrideMemory: 4 },
                       "helm");
      expect(s.mem).toBe("8Gi");
      expect(s.text).toContain("memory request of 4 MB");
      expect(s.text).toContain("helm-crane chart cannot set the allocation mode");
      expect(s.text).toContain("Raise or clear it in Location settings");
      plain(s.text);
    });

  test("one half above the minimum sizes the bundle; the other half is named",
    () => {
      const s = stated(null, null, { overrideCPU: 4, overrideMemory: 4096 });
      expect(s.kind).toBe("location");
      expect(s.cpu).toBe("4");
      expect(s.mem).toBe("8Gi");
      expect(s.text).toContain("memory request of 4096 MB");
    });

  test("docker states no size, only a request below the minimum", () => {
    const none = stated(null, null, { overrideCPU: 4, overrideMemory: 16384 },
                        "docker");
    expect(none.kind).toBe("docker");
    expect(none.text).toBe("");
    const low = stated(null, null, { overrideCPU: 1, overrideMemory: null },
                       "docker");
    expect(low.text).toContain("docker agent starts engines with the "
      + "location's value");
    plain(low.text);
  });

  test("a location read and holding nothing is the default, said so", () => {
    const s = stated(null, null, { overrideCPU: null, overrideMemory: null });
    expect(s.kind).toBe("default");
    expect(s.text).toContain("2 CPU / 8Gi");
    expect(s.text).toContain("minimum");
    expect(s.text).toContain("Engines request the same");
    plain(s.text);
  });

  test("no location to read is its own state, not the default's wording", () => {
    const s = stated(null, null, null);
    expect(s.kind).toBe("noLocation");
    expect(s.cpu).toBe("2");
    expect(s.text).not.toContain("sets no engine requests");
  });

  test("on manifests, options replace the location's requests outright", () => {
    const s = stated("8", "32Gi", { overrideCPU: 4, overrideMemory: 16384 });
    expect(s.kind).toBe("override");
    expect(s.cpu).toBe("8");
    expect(s.mem).toBe("32Gi");
    expect(s.text).toContain("8 CPU / 32Gi");
    expect(s.text).toContain("4 CPU / 16Gi");
    expect(s.text).toContain("request and run at the bundle's size");
    plain(s.text);
  });

  test("on helm, options against the location's requests say they disagree",
    () => {
      const s = stated("8", "32Gi", { overrideCPU: 4, overrideMemory: 16384 },
                       "helm");
      expect(s.kind).toBe("override");
      expect(s.text).toContain("scheduler places engines on those");
      plain(s.text);
    });

  test("options matching the location are not an override", () => {
    const s = stated("4", "16Gi", { overrideCPU: 4, overrideMemory: 16384 });
    expect(s.kind).toBe("bundle");
    expect(s.text).toContain("match");
  });

  test("options against a location holding nothing say what that costs", () => {
    const s = stated("4", "16Gi", { overrideCPU: null, overrideMemory: null });
    expect(s.kind).toBe("bundle");
    expect(s.text).toContain("4 CPU / 16Gi");
    expect(s.text).toContain("Engines request the same");
  });

  test("options with nothing to read stay a plain statement", () => {
    const s = stated("4", "16Gi", null);
    expect(s.kind).toBe("bundle");
    expect(s.text).not.toContain("no engine requests");
  });

  test("an option below the minimum says the bundle is refused", () => {
    const s = stated("1", "4Gi", null);
    expect(s.kind).toBe("belowFloor");
    expect(s.text).toContain("1 CPU / 4Gi");
    expect(s.text).toContain("refused");
    plain(s.text);
  });
});
