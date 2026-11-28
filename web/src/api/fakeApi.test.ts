import { expect, it } from "vitest";
import { FakeApi } from "./fakeApi";
import { ConflictError } from "./api";
it("seeds 22 members: 3 tanks, 4 healers, 15 DPS, 2 tentative and 1 withdrawn", async () => {
  const b = await new FakeApi().getBoard("siege-01");
  expect(b.members).toHaveLength(22);
  expect(b.members.filter((m) => m.role === "Tank")).toHaveLength(3);
  expect(b.members.filter((m) => m.role === "Healer")).toHaveLength(4);
  expect(b.members.filter((m) => m.role === "DPS")).toHaveLength(15);
  expect(b.members.filter((m) => m.status === "tentative")).toHaveLength(2);
  expect(b.members.filter((m) => m.withdrawn)).toHaveLength(1);
});
it("increments versions and rejects a stale board with ConflictError", async () => {
  const api = new FakeApi();
  const b = await api.getBoard("siege-01");
  expect((await api.saveBoard("siege-01", b)).version).toBe(2);
  await expect(api.saveBoard("siege-01", b)).rejects.toBeInstanceOf(ConflictError);
});
it("publishing stamps the board and clears its changed status", async () => {
  const api = new FakeApi();
  const b = await api.getBoard("siege-01");
  await api.saveBoard("siege-01", { ...b, changedSincePublish: true });
  expect((await api.publish("siege-01")).messageUrl).toMatch(/^https:\/\/discord.com\//);
  const saved = await api.getBoard("siege-01");
  expect(saved.publishedAt).not.toBeNull();
  expect(saved.changedSincePublish).toBe(false);
  expect(saved.version).toBe(3);
});
