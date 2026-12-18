import { z } from "zod";
export const plates = [
  "GUEST7",
  "BAY204",
  "PINE12",
  "SAMPLE2",
  "DEMO42",
] as const;
export const areas = [
  "Courtyard",
  "Garden gate",
  "North row",
  "Visitor lot",
  "South lot",
  "East garage",
] as const;
export const kinds = ["hoa", "condo", "apartments", "other"] as const;
export const kindsText = ["HOA", "Condominium", "Apartments", "Other property"];
export const names = [
  "Willow Court",
  "Juniper Walk",
  "Harbor Place",
  "Cedar Park",
];
export const options = z
  .object({
    kind: z.enum(kinds),
    homes: z.number().int().min(3).max(2500),
    capacity: z.number().int().min(1).max(8),
    hours: z.number().int().min(1).max(168),
    zones: z
      .array(z.enum(areas))
      .min(1)
      .max(6)
      .refine((a) => new Set(a).size === a.length),
  })
  .strict();
export type Config = z.infer<typeof options>;
export const initial: Config = {
  kind: "hoa",
  homes: 48,
  capacity: 1,
  hours: 24,
  zones: areas.slice(0, 3),
};
export const action = z.discriminatedUnion("kind", [
  z
    .object({
      kind: z.literal("register"),
      plate: z.enum(plates),
      hours: z.number().int().min(1).max(168),
    })
    .strict(),
  z.object({ kind: z.literal("end"), plate: z.enum(plates) }).strict(),
  z
    .object({
      kind: z.literal("check"),
      zone: z.enum(areas),
      plate: z.enum(plates),
      incident: z.boolean(),
    })
    .strict(),
  z.object({ kind: z.literal("empty"), zone: z.enum(areas) }).strict(),
  z.object({ kind: z.literal("resolve"), id: z.string().uuid() }).strict(),
]);
export type Action = z.infer<typeof action>;
export type Log = {
  id: string;
  at: number;
  label: string;
  plate?: string;
  area?: string;
  incident?: boolean;
  done?: boolean;
  valid?: boolean;
};
export type Data = {
  config: Config;
  permits: { plate: string; until: number; home: number }[];
  log: Log[];
};
export type Room = {
  id: string;
  expires: number;
  version: number;
  data: Data;
  now: number;
};
export const H = 3600000;
export function seed(config: Config, now: number): Data {
  const [one, two] = config.zones;
  return {
    config,
    permits: [
      { plate: "SAMPLE2", until: now + 4 * H, home: 102 },
      { plate: "PINE12", until: now + 2 * H, home: 103 },
    ],
    log: [
      {
        id: crypto.randomUUID(),
        at: now - 3 * 60000,
        label: "Permit missing",
        area: one,
        plate: "DEMO42",
        incident: true,
        valid: false,
      },
      {
        id: crypto.randomUUID(),
        at: now - 9 * 60000,
        label: "Permit verified",
        area: one,
        plate: "SAMPLE2",
        valid: true,
      },
      {
        id: crypto.randomUUID(),
        at: now - 15 * 60000,
        label: "Empty area logged",
        area: two || one,
      },
      {
        id: crypto.randomUUID(),
        at: now - 19 * 60000,
        label: "Permit verified",
        area: one,
        plate: "PINE12",
        valid: true,
      },
    ],
  };
}
export function change(data: Data, a: Action, now: number) {
  const { log, config } = data;
  if (log.length >= 100)
    return "This practice session is full. Start a fresh demo.";
  data.permits = data.permits.filter((p) => p.until > now);
  const item: Log = { id: crypto.randomUUID(), at: now, label: "" };
  if (a.kind === "resolve") {
    const row = log.find((l) => l.id === a.id && l.incident && !l.done);
    if (!row) return "This case has already been reviewed.";
    row.done = true;
    item.label = "Case reviewed";
    item.plate = row.plate;
  } else if (a.kind === "register") {
    if (a.hours > config.hours)
      return "That visit is longer than the guest limit.";
    if (data.permits.some((p) => p.plate === a.plate))
      return "This vehicle already has a permit.";
    if (data.permits.filter((p) => p.home === 101).length >= config.capacity)
      return "Home 101 has reached its limit. End a permit first.";
    data.permits.push({ plate: a.plate, until: now + a.hours * H, home: 101 });
    item.label = "Guest registered";
    item.plate = a.plate;
  } else if (a.kind === "end") {
    const i = data.permits.findIndex(
      (p) => p.plate === a.plate && p.home === 101,
    );
    if (i < 0) return "That permit is no longer active.";
    data.permits.splice(i, 1);
    item.label = "Permit ended";
    item.plate = a.plate;
  } else {
    if (!config.zones.includes(a.zone))
      return "Choose an area at this property.";
    item.area = a.zone;
    if (a.kind === "empty") item.label = "Empty area logged";
    else {
      item.plate = a.plate;
      item.valid = data.permits.some((p) => p.plate === a.plate);
      if (a.incident && item.valid) return "A permit is active. Check again.";
      if (
        a.incident &&
        log.some((l) => l.plate === a.plate && l.incident && now - l.at < H)
      )
        return "A case already exists from the last hour.";
      item.incident = a.incident;
      item.label = a.incident
        ? "Permit missing"
        : item.valid
          ? "Permit verified"
          : "Vehicle checked";
    }
  }
  log.unshift(item);
  return null;
}
