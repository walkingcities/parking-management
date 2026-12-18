// Snapshot state lives entirely after #. Rebuild the board from validated sample
// actions, never from user-supplied event labels, permits or HTML.
import { z } from "zod";
import {
  action,
  options,
  seed,
  change,
  H,
  type Room,
  type Action,
  type Config,
} from "./model.ts";

const snapshot = z.tuple([
  z.literal(1),
  z.number().int().positive().safe(),
  options,
  z
    .array(
      z.tuple([
        z
          .number()
          .int()
          .min(0)
          .lt(2 * H),
        action,
      ]),
    )
    .max(96),
]);
type Snapshot = z.infer<typeof snapshot>;
type Request =
  | { create: Config }
  | { id: string; action?: Action; version?: number };
export class Problem extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}
function pack(s: Snapshot) {
  return btoa(JSON.stringify(s))
    .replaceAll("/", "_")
    .replaceAll("+", "-")
    .replace(/=+$/, "");
}
function unpack(id: string) {
  try {
    if (id.length > 16000 || !/^[\w-]+$/.test(id)) throw new Error();
    return snapshot.parse(
      JSON.parse(atob(id.replaceAll("_", "/").replaceAll("-", "+"))),
    );
  } catch {
    throw new Problem(
      "This snapshot is incomplete. Ask for the full link or start fresh.",
      400,
    );
  }
}
// Stable fictional event identifiers keep review actions portable between devices.
function eventId(n: number) {
  return "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
}
export async function api(body: Request, now = Date.now()): Promise<Room> {
  const s: Snapshot =
    "create" in body
      ? [1, now, options.parse(body.create), []]
      : unpack(body.id);
  const [, start, config, events] = s;
  const expires = start + 2 * H;
  if (now >= expires || start > now + 60000)
    throw new Problem(
      "This snapshot expired or the device clock is off. Start a new demo.",
      410,
    );
  const data = seed(config, start);
  data.log.forEach((l, i) => (l.id = eventId(i)));
  if ("action" in body && body.action) {
    if (body.version !== events.length)
      throw new Problem("Reopen the snapshot and try again.", 409);
    events.push([
      Math.max(events.at(-1)?.[0] ?? 0, now - start),
      action.parse(body.action),
    ]);
  }
  let previous = 0;
  for (const [offset, a] of events) {
    if (offset < previous || start + offset > now + 60000)
      throw new Problem("Check the snapshot and device time.", 400);
    previous = offset;
    const error = change(data, a, start + offset);
    if (error) throw new Problem(error, 422);
    data.log[0].id = eventId(data.log.length - 1);
  }
  const id = pack(s);
  if (id.length > 16000)
    throw new Problem(
      "This snapshot is full. Start fresh to keep practicing.",
      422,
    );
  return { id, expires, version: events.length, data, now };
}
