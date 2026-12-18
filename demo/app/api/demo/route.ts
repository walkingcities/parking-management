import { env } from "cloudflare:workers";
import { z } from "zod";
import { options, action, seed, change, H, type Data } from "../../model";
const payload = z.union([
  z.object({ create: options }).strict(),
  z.object({ id: z.string().uuid() }).strict(),
  z
    .object({ id: z.string().uuid(), version: z.number().int().min(0), action })
    .strict(),
]);
function reply(body: unknown, status = 200) {
  return Response.json(body, {
    status,
    headers: { "Cache-Control": "private, no-store" },
  });
}
export async function POST(req: Request) {
  if (
    req.headers.get("content-type") !== "application/json" ||
    req.headers.get("sec-fetch-site") === "cross-site"
  )
    return reply({ error: "Invalid request." }, 400);
  const size = Number(req.headers.get("content-length"));
  if (size > 3000) return reply({ error: "Use sample values only." }, 413);
  const input = payload.safeParse(await req.json().catch(() => null));
  if (!input.success) return reply({ error: "Check the sample values." }, 400);
  const body = input.data,
    db = env.DB!,
    now = Date.now();
  if ("create" in body) {
    const id = crypto.randomUUID(),
      expires = now + 2 * H,
      data = seed(body.create, now);
    await db.batch([
      db
        .prepare(
          "DELETE FROM demo_sessions WHERE id IN (SELECT id FROM demo_sessions WHERE expires<=? LIMIT 100)",
        )
        .bind(now),
      db
        .prepare(
          "INSERT INTO demo_sessions (id,expires,version,state) VALUES (?,?,0,?)",
        )
        .bind(id, expires, JSON.stringify(data)),
    ]);
    return reply({ id, expires, version: 0, data, now });
  }
  const row = await db
    .prepare("SELECT * FROM demo_sessions WHERE id=? AND expires>?")
    .bind(body.id, now)
    .first<{ expires: number; version: number; state: string }>();
  if (!row)
    return reply({ error: "This session has ended. Start another demo." }, 410);
  const data = JSON.parse(row.state) as Data;
  let version = row.version;
  if ("action" in body) {
    const stale = () =>
      reply(
        {
          error:
            "The session changed on another device. Check the latest records and try again.",
        },
        409,
      );
    if (body.version !== version) return stale();
    const error = change(data, body.action, now);
    if (error) return reply({ error }, 422);
    const updated = await db
      .prepare(
        "UPDATE demo_sessions SET state=?,version=version+1 WHERE id=? AND version=? AND expires>?",
      )
      .bind(JSON.stringify(data), body.id, version, now)
      .run();
    if (!updated.meta.changes) return stale();
    version++;
  }
  return reply({ id: body.id, expires: row.expires, version, data, now });
}
