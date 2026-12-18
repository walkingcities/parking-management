import { test } from "node:test";
import assert from "node:assert/strict";
import { api } from "./app/snapshot.ts";
import { initial, H } from "./app/model.ts";

const now = 1800000000000;
const fresh = () => api({ create: initial }, now);
const update = ({ id, version }, action) =>
  api({ id, version, action }, now + 500);
const register = { kind: "register", plate: "GUEST7", hours: 1 };
test("shared permit survives a new tab but changes do not cross copies", async () => {
  const base = await fresh();
  const resident = await update(base, register);
  const patrol = await api({ id: resident.id }, now + 1000);
  assert.deepEqual(patrol.data, resident.data);
  const logged = await update(patrol, {
    kind: "check",
    plate: "GUEST7",
    zone: "North row",
    incident: false,
  });
  assert.equal(logged.data.log[0].valid, true);
  assert.equal((await api({ id: resident.id }, now + 5000)).version, 1);
  assert.equal((await api({ id: base.id }, now + 5000)).data.permits.length, 2);
  assert.equal(logged.id.includes("/"), false);
  const ended = await update(resident, { kind: "end", plate: "GUEST7" });
  assert.equal(ended.data.permits.length, 2);
});
test("stable case IDs and duplicate guards", async () => {
  const room = await fresh();
  const a = {
    kind: "check",
    plate: "BAY204",
    zone: "North row",
    incident: true,
  };
  const report = await update(room, a);
  await assert.rejects(update(report, a), /already exists/);
  const review = await update(report, {
    kind: "resolve",
    id: report.data.log[0].id,
  });
  assert.equal(
    (await api({ id: review.id }, now + 999)).data.log[1].done,
    true,
  );
});
test("expiration and bad inputs", async () => {
  const room = await fresh();
  await assert.rejects(api({ id: room.id }, now + 2 * H), /expired/);
  await assert.rejects(api({ id: "malformed" }, now), /incomplete/);
  await assert.rejects(api({ id: "a".repeat(17000) }, now), /incomplete/);
  await assert.rejects(update(room, { ...register, plate: "UNLISTED" }));
  await assert.rejects(update(room, { ...register, hours: 25 }), /longer/);
  await assert.rejects(
    update(await update(room, register), { ...register, plate: "BAY204" }),
    /limit/,
  );
});
