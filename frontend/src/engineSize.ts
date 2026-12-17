// The engine size the configure step states, and the floor the sizing card
// holds custom sizes to. A location's overrideCPU/overrideMemory size the
// bundle only above BlazeMeter's minimum, each half on its own, as
// bundle_options.resolve_engine_limits does. Plain prose: it renders as text.
import { EngineMinimum } from "./api";
import { STANDARD_SIZE } from "./optionGroups";

/** "2" -> 2, "500m" -> 0.5. null for anything unparseable, never zero. */
export function cpuCores(q: string): number | null {
  const m = /^(\d+(?:\.\d+)?)(m?)$/.exec(q.trim());
  if (!m) return null;
  const n = Number(m[1]);
  return m[2] === "m" ? n / 1000 : n;
}

/** "8Gi" -> 8192, "512Mi" -> 512 (MB). Binary suffixes only; a bare number
 *  would be bytes and is refused rather than guessed. */
export function memMb(q: string): number | null {
  const m = /^(\d+(?:\.\d+)?)(Gi|Mi)$/.exec(q.trim());
  if (!m) return null;
  const n = Number(m[1]);
  return m[2] === "Gi" ? n * 1024 : n;
}

const MEM_SUFFIX_BYTES: Record<string, number> = {
  "": 1, Ki: 2 ** 10, Mi: 2 ** 20, Gi: 2 ** 30, Ti: 2 ** 40, Pi: 2 ** 50,
  Ei: 2 ** 60, k: 1e3, M: 1e6, G: 1e9, T: 1e12, P: 1e15, E: 1e18,
};

/** Any memory quantity the generator parses, in bytes, as
 *  quantity.parse_memory reads it: a bare number is bytes. null if it does not
 *  parse. */
export function memBytes(q: string): number | null {
  const m = /^(\d+(?:\.\d+)?)([A-Za-z]*)$/.exec(q.trim());
  if (!m || !(m[2] in MEM_SUFFIX_BYTES)) return null;
  return Number(m[1]) * MEM_SUFFIX_BYTES[m[2]];
}

/** Why a typed engine limit is refused, or null. Only a value that parses and
 *  is below the floor is refused here; one that does not parse is left to the
 *  generator, which names the field. */
export function belowFloor(
  which: "cpu" | "mem", value: string, floor: EngineMinimum,
): string | null {
  if (!value.trim()) return null;
  const small = which === "cpu"
    ? (cpuCores(value) ?? Infinity) < (cpuCores(floor.cpu) ?? 0)
    : (memBytes(value) ?? Infinity) < (memBytes(floor.mem) ?? 0);
  if (!small) return null;
  const min = which === "cpu" ? `${floor.cpu} CPU` : floor.mem;
  return `${value.trim()} is below BlazeMeter's minimum of ${min} per engine. `
    + `Enter ${min} or more, or pick a size from the list.`;
}

/** overrideCPU (whole cores, per the API) as the quantity the bundle emits. */
function cpuQuantity(cores: number): string {
  return Number.isInteger(cores) ? String(cores)
    : `${Math.round(cores * 1000)}m`;
}

/** overrideMemory (MB, read as Mi) as emitted: Gi where whole, Mi otherwise. */
function memQuantity(mb: number): string {
  return mb % 1024 === 0 ? `${mb / 1024}Gi` : `${mb}Mi`;
}

/** What the configure step states about the engine size. `kind` is where the
 *  figure came from: the location's requests, the default (a location that
 *  sizes nothing), noLocation (nothing to read, as in manual entry), bundle
 *  options ("override" where they replace the location's size), an option
 *  below the floor, or docker, which carries no engine limits. */
export interface SizeStatement {
  kind: "location" | "default" | "noLocation" | "bundle" | "override"
    | "belowFloor" | "docker";
  /** The size the bundle will carry, as the quantities it emits. */
  cpu: string;
  mem: string;
  /** Empty only for docker with nothing to say. */
  text: string;
}

/** What crane does with a location override below the floor, per format. */
function lowOverrideText(
  low: string[], format: string, floorSize: string,
): string {
  if (!low.length) return "";
  const named = low.join(" and ");
  const lead = `This location sets an engine ${named}, below BlazeMeter's `
    + `minimum of ${floorSize} per engine, so the bundle does not use it.`;
  if (format === "helm") {
    return `${lead} The helm-crane chart cannot set the allocation mode, so `
      + "crane makes it the engine request, and engines are placed on nodes "
      + "with less room than they need. Raise or clear it in Location settings.";
  }
  if (format === "docker") {
    return `${lead} A docker agent starts engines with the location's value. `
      + "Raise or clear it in Location settings.";
  }
  return `${lead} The bundle sets the allocation mode to LIMITS, so crane `
    + "ignores it and engines request the bundle's size.";
}

export function sizeStatement(
  cpuOpt: string | null | undefined,
  memOpt: string | null | undefined,
  /** The selected location, or null where there is none to read. */
  location: { overrideCPU?: number | null; overrideMemory?: number | null }
    | null,
  /** The output format: manifests, helm or docker. */
  format: string,
  floor: EngineMinimum,
): SizeStatement {
  const optCpu = typeof cpuOpt === "string" && cpuOpt.trim() ? cpuOpt : null;
  const optMem = typeof memOpt === "string" && memOpt.trim() ? memOpt : null;
  const floorCpu = cpuCores(floor.cpu) ?? 0;
  const floorMb = memMb(floor.mem) ?? 0;
  const floorSize = `${floor.cpu} CPU / ${floor.mem}`;
  // Zero reads as unset, as it does in the generator.
  const rawCpu = location?.overrideCPU || null;
  const rawMem = location?.overrideMemory || null;
  const locCpu = rawCpu !== null && rawCpu > floorCpu ? rawCpu : null;
  const locMem = rawMem !== null && rawMem > floorMb ? rawMem : null;
  const low = [
    ...(rawCpu !== null && rawCpu < floorCpu
      ? [`CPU request of ${rawCpu}`] : []),
    ...(rawMem !== null && rawMem < floorMb
      ? [`memory request of ${rawMem} MB`] : []),
  ];
  const lowText = lowOverrideText(low, format, floorSize);
  const withLow = (text: string) => (lowText ? `${text} ${lowText}` : text);

  if (format === "docker") {
    return { kind: "docker", cpu: STANDARD_SIZE.cpu, mem: STANDARD_SIZE.mem,
             text: lowText };
  }

  const fromLoc = {
    cpu: locCpu === null ? STANDARD_SIZE.cpu : cpuQuantity(locCpu),
    mem: locMem === null ? STANDARD_SIZE.mem : memQuantity(locMem),
  };
  const locSized = locCpu !== null || locMem !== null;
  const cpu = optCpu ?? fromLoc.cpu;
  const mem = optMem ?? fromLoc.mem;
  const size = `${cpu} CPU / ${mem}`;

  if (optCpu || optMem) {
    const optLow = (optCpu && belowFloor("cpu", optCpu, floor))
      || (optMem && belowFloor("mem", optMem, floor));
    if (optLow) {
      return {
        kind: "belowFloor", cpu, mem,
        text: `This bundle's engine size of ${size} is below BlazeMeter's `
          + `minimum of ${floorSize} per engine, so the bundle is refused. `
          + "Raise it on the sizing card in step 1, or clear it to use the "
          + "default.",
      };
    }
    const base = `Engines run at ${size} per engine, set in this bundle's `
      + "options (an imported profile, or the sizing on the first step).";
    if (!location) return { kind: "bundle", cpu, mem, text: base };
    const same = cpuCores(cpu) !== null && memMb(mem) !== null
      && cpuCores(cpu) === cpuCores(fromLoc.cpu)
      && memMb(mem) === memMb(fromLoc.mem);
    if (!locSized || same) {
      return {
        kind: "bundle", cpu, mem,
        text: withLow(locSized
          ? `Engines run at ${size} per engine, set in this bundle's `
            + "options and matching the location's engine requests."
          : `${base} Engines request the same, so each is placed on a node `
            + "with room for it."),
      };
    }
    const locSize = `${fromLoc.cpu} CPU / ${fromLoc.mem}`;
    return {
      kind: "override", cpu, mem,
      text: withLow(format === "helm"
        ? `This bundle's engine size of ${size} differs from the location's `
          + `engine requests of ${locSize}. Crane takes the requests from the `
          + "location, so the scheduler places engines on those while they "
          + "run at the bundle's size. Change the size, or change the "
          + "location in Location settings, to bring them together."
        : `This bundle's engine size of ${size} replaces the location's `
          + `engine requests of ${locSize}. The bundle sets the allocation `
          + "mode to LIMITS, so engines request and run at the bundle's size."),
    };
  }

  if (!location) {
    return {
      kind: "noLocation", cpu, mem,
      text: `Engines run at ${size} per engine, the documented default. A `
        + "location whose engine requests are above that sizes its bundles "
        + "to match; nothing here can read one, so check them in BlazeMeter.",
    };
  }
  if (locSized) {
    return {
      kind: "location", cpu, mem,
      text: withLow(`Engines run at ${size} per engine, from this location's `
        + "engine requests. The bundle carries the same figure as limits, so "
        + "requests and limits match. Change it in Location settings on the "
        + "agent step; the bundle follows the location."),
    };
  }
  return {
    kind: "default", cpu, mem,
    text: lowText
      ? `Engines run at ${size} per engine, the documented default. ${lowText}`
      : `Engines run at ${size} per engine, the documented default. Engines `
        + "request the same, so each is placed on a node with room for it.",
  };
}
