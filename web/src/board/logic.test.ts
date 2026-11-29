import { describe, it, expect } from "vitest";
import { FakeApi } from "@/api/fakeApi";
import {
  balance,
  changed,
  deleteShiver,
  emptyRoles,
  candidates,
  destinations,
  moveMember,
  shiverOf,
  toggleLock,
  newShiver,
  numbered,
  renameShiver,
  warnings,
} from "./logic";
import type { Static } from "@/api/types";
const seed = () => new FakeApi().getBoard("siege-01");
const party = (memberIds: string[]): Static => ({
  id: "test",
  name: "Test",
  memberIds,
  locked: false,
});
describe("Board rules", () => {
  it("counts 1 tank, 1 healer, and 4 DPS in a balanced six-person party", async () => {
    const b = await seed();
    expect(balance(b, party(["m1", "m4", "m8", "m9", "m10", "m11", "missing"]))).toEqual({
      Tank: 1,
      Healer: 1,
      DPS: 4,
    });
  });
  it("warns about missing tank, missing healer, and a party that is not full", async () => {
    const b = await seed();
    expect(warnings(b, party([]))).toEqual(["No tank", "No healer", "6 open slots"]);
  });
  it("warns, without blocking, about multiple tanks and healers", async () => {
    const b = await seed();
    const s = party(["m1", "m2", "m4", "m5"]);
    b.statics.push(s);
    const moved = moveMember(b, "m6", "test");
    expect(moved.error).toBeNull();
    expect(warnings(moved.board, moved.board.statics.find((p) => p.id === "test") ?? s)).toEqual([
      "More than one tank",
      "More than one healer",
      "1 open slot",
    ]);
  });
  it("has no warnings for a balanced full party", async () => {
    expect(warnings(await seed(), party(["m1", "m4", "m8", "m9", "m10", "m11"]))).toEqual([]);
  });
  it("assigns and moves a member, leaving each member in only one party", async () => {
    const b = await seed();
    const moved = moveMember(b, "m8", "s2");
    expect(moved.error).toBeNull();
    expect(moved.board.statics.find((s) => s.id === "s2")?.memberIds).toContain("m8");
    expect(moved.board.statics.find((s) => s.id === "s1")?.memberIds).not.toContain("m8");
    const assigned = moveMember(b, "m3", "s2");
    expect(assigned.board.statics.find((s) => s.id === "s2")?.memberIds).toContain("m3");
    expect(b.statics.find((s) => s.id === "s2")?.memberIds).not.toContain("m3");
  });
  it("unassigns back to the tray", async () => {
    const moved = moveMember(await seed(), "m1", null);
    expect(moved.board.statics.every((s) => !s.memberIds.includes("m1"))).toBe(true);
  });
  it("refuses a seventh member and leaves the source unchanged", async () => {
    const b = await seed();
    expect(moveMember(b, "m2", "s1")).toEqual({ board: b, error: "This shiver is full (6/6)" });
  });
  it("rejects unknown members and parties", async () => {
    const b = await seed();
    expect(moveMember(b, "unknown", "s2").error).toBe("Member not found");
    expect(moveMember(b, "m3", "unknown").error).toBe("Shiver not found");
  });
  it("does not allow a withdrawn member to be assigned, but permits unassignment", async () => {
    const b = await seed();
    expect(moveMember(b, "m22", "s2").error).toBe("This member is no longer signed up");
    expect(moveMember(b, "m22", null).error).toBeNull();
  });
  it("placing a member in the same party is a no-op", async () => {
    const b = await seed();
    expect(moveMember(b, "m1", "s1")).toEqual({ board: b, error: null });
  });
  it("deletes a party and returns all its members to the unassigned pool", async () => {
    const b = await seed();
    const next = deleteShiver(b, "s1");
    expect(next.statics.flatMap((s) => s.memberIds)).not.toContain("m1");
    expect(next.members).toEqual(b.members);
    expect(next.statics).toHaveLength(2);
  });
  it("renames only the chosen party", async () => {
    const next = renameShiver(await seed(), "s2", "Great White");
    expect(next.statics.find((s) => s.id === "s2")?.name).toBe("Great White");
    expect(next.statics.find((s) => s.id === "s1")?.name).toBe("Hammerhead");
  });
  it("creates empty parties with shark species names and falls back after all six are used", async () => {
    let b = await seed();
    b = newShiver(b, "s4");
    expect(b.statics.at(-1)).toEqual({ id: "s4", name: "Bull", memberIds: [], locked: false });
    b = newShiver(b, "s5");
    b = newShiver(b, "s6");
    b = newShiver(b, "s7");
    expect(b.statics.at(-1)?.name).toBe("Shiver 7");
  });
  it("marks edits after publishing, but not unpublished edits", async () => {
    const b = await seed();
    expect(changed(b).changedSincePublish).toBe(false);
    expect(changed({ ...b, publishedAt: "2026-11-28T00:00:00Z" }).changedSincePublish).toBe(true);
  });
  it("empty slots show required roles and never exceed six slots", async () => {
    const b = await seed();
    expect(emptyRoles(b, party(["m8", "m9"]))).toEqual(["Tank", "Healer", "DPS", "DPS"]);
    expect(emptyRoles(b, party(["m1", "m2", "m4", "m5", "m8"]))).toEqual(["DPS"]);
    expect(emptyRoles(b, party(["m1", "m4", "m8", "m9", "m10", "m11"]))).toEqual([]);
  });
  it("finds the shiver a member is in", async () => {
    const b = await seed();
    expect(shiverOf(b, "m2")?.name).toBe("Mako");
    expect(shiverOf(b, "m3")).toBeUndefined();
  });
  it("locks and unlocks one shiver, and a locked one keeps its members", async () => {
    const b = toggleLock(await seed(), "s2");
    expect(b.statics.map((s) => s.locked)).toEqual([false, true, false]);
    expect(moveMember(b, "m2", null).error).toBe("Unlock Mako to change it");
    expect(moveMember(b, "m3", "s2").error).toBe("Unlock Mako to change it");
    expect(toggleLock(b, "s2").statics.every((s) => !s.locked)).toBe(true);
  });
  it("lists where a member can go: needing their role first, then open, full, locked", async () => {
    const b = toggleLock(newShiver(await seed(), "s4"), "s4");
    const healer = b.members.find((m) => m.userId === "m6");
    const kael = b.members.find((m) => m.userId === "m8");
    const places = (m: typeof healer) =>
      destinations(b, m!).map((d) => `${d.party.name}:${d.status}`);
    expect(places(healer)).toEqual(["Tiger:needs", "Mako:open", "Hammerhead:full", "Bull:locked"]);
    expect(places(kael)).toEqual(["Mako:needs", "Tiger:needs", "Bull:locked"]);
  });
  it("offers unassigned members for a slot, its role first, by class then name", async () => {
    const b = await seed();
    const picked = candidates(b, "Healer").map((m) => m.name);
    expect(picked.slice(0, 3)).toEqual(["Elowen", "Solstice", "Brutus"]);
    expect(picked).not.toContain("Wraith"); // withdrawn
    expect(picked).not.toContain("Aegis"); // already placed
    expect(picked.at(-1)).toBe("Morrigan"); // no class goes last
  });
  it("sorts members with no class by name", async () => {
    const b = await seed();
    b.members = b.members.map((m) => (m.role === "Healer" ? { ...m, className: null } : m));
    expect(
      candidates(b, "Healer")
        .slice(0, 2)
        .map((m) => m.name),
    ).toEqual(["Elowen", "Solstice"]);
  });
  it("numbers statics by their place, as the team calls them", async () => {
    const b = await seed();
    expect(b.statics.map((s) => numbered(b, s))).toEqual(["1. Hammerhead", "2. Mako", "3. Tiger"]);
    const after = deleteShiver(b, "s1");
    expect(after.statics.map((s) => numbered(after, s))).toEqual(["1. Mako", "2. Tiger"]);
  });
});
