import type { Board, Member, Role, Static } from "@/api/types";
export const roles: Role[] = ["Tank", "Healer", "DPS"];
export const targets: Record<Role, number> = { Tank: 1, Healer: 1, DPS: 4 };
export const species = ["Hammerhead", "Mako", "Tiger", "Bull", "Thresher", "Reef"];
export function balance(board: Board, party: Static): Record<Role, number> {
  const counts = { Tank: 0, Healer: 0, DPS: 0 };
  for (const id of party.memberIds) {
    const member = board.members.find((m) => m.userId === id);
    if (member?.role) counts[member.role]++;
  }
  return counts;
}
export function warnings(board: Board, party: Static): string[] {
  const counts = balance(board, party);
  const result: string[] = [];
  if (counts.Tank === 0) result.push("No tank");
  if (counts.Tank > 1) result.push("More than one tank");
  if (counts.Healer === 0) result.push("No healer");
  if (counts.Healer > 1) result.push("More than one healer");
  const open = 6 - party.memberIds.length;
  if (open > 0) result.push(`${open} open ${open === 1 ? "slot" : "slots"}`);
  return result;
}
export function changed(board: Board): Board {
  return { ...board, changedSincePublish: board.publishedAt !== null };
}
export function moveMember(
  board: Board,
  memberId: string,
  targetId: string | null,
): { board: Board; error: string | null } {
  const member = board.members.find((m) => m.userId === memberId);
  if (!member) return { board, error: "Member not found" };
  if (member.withdrawn && targetId !== null)
    return { board, error: "This member is no longer signed up" };
  const target = board.statics.find((s) => s.id === targetId);
  if (targetId !== null && !target) return { board, error: "Shiver not found" };
  if (target?.memberIds.includes(memberId)) return { board, error: null };
  const source = shiverOf(board, memberId);
  for (const party of [source, target])
    if (party?.locked) return { board, error: `Unlock ${party.name} to change it` };
  if (target && target.memberIds.length >= 6) return { board, error: "This shiver is full (6/6)" };
  return {
    board: changed({
      ...board,
      statics: board.statics.map((s) => ({
        ...s,
        memberIds: [
          ...s.memberIds.filter((id) => id !== memberId),
          ...(s.id === targetId ? [memberId] : []),
        ],
      })),
    }),
    error: null,
  };
}
export function deleteShiver(board: Board, id: string): Board {
  return changed({ ...board, statics: board.statics.filter((s) => s.id !== id) });
}
export function renameShiver(board: Board, id: string, name: string): Board {
  return changed({
    ...board,
    statics: board.statics.map((s) => (s.id === id ? { ...s, name } : s)),
  });
}
export function newShiver(board: Board, id: string): Board {
  return changed({
    ...board,
    statics: [
      ...board.statics,
      {
        id,
        name:
          species.find((name) => !board.statics.some((s) => s.name === name)) ??
          `Shiver ${board.statics.length + 1}`,
        memberIds: [],
        locked: false,
      },
    ],
  });
}
export function emptyRoles(board: Board, party: Static): Role[] {
  const counts = balance(board, party);
  const missing = roles.flatMap((role) =>
    Array<Role>(Math.max(0, targets[role] - counts[role])).fill(role),
  );
  return missing.slice(0, Math.max(0, 6 - party.memberIds.length));
}

export function shiverOf(board: Board, memberId: string): Static | undefined {
  return board.statics.find((s) => s.memberIds.includes(memberId));
}
export function toggleLock(board: Board, id: string): Board {
  return changed({
    ...board,
    statics: board.statics.map((s) => (s.id === id ? { ...s, locked: !s.locked } : s)),
  });
}
/** Where a member could go, best fit first: shivers that need their role, then
 * open ones, then full or locked ones (shown, but not available). */
export type Destination = { party: Static; status: "needs" | "open" | "full" | "locked" };
export function destinations(board: Board, member: Member): Destination[] {
  const order = { needs: 0, open: 1, full: 2, locked: 3 };
  return board.statics
    .filter((party) => !party.memberIds.includes(member.userId))
    .map((party): Destination => {
      if (party.locked) return { party, status: "locked" };
      if (party.memberIds.length >= 6) return { party, status: "full" };
      const needs = member.role !== null && emptyRoles(board, party).includes(member.role);
      return { party, status: needs ? "needs" : "open" };
    })
    .sort((a, b) => order[a.status] - order[b.status]);
}
/** Unassigned members who can be placed, the given role first, by class then name. */
export function candidates(board: Board, role: Role): Member[] {
  const assigned = new Set(board.statics.flatMap((s) => s.memberIds));
  const rank = (m: Member) => (m.role === role ? 0 : 1) + (m.className ? 0 : 0.5);
  return board.members
    .filter((m) => !assigned.has(m.userId) && !m.withdrawn)
    .sort(
      (a, b) =>
        rank(a) - rank(b) ||
        (a.className ?? "").localeCompare(b.className ?? "") ||
        a.name.localeCompare(b.name),
    );
}

/** The team calls statics by number, so names show it first: "2. Mako". */
export function numbered(board: Board, party: Static): string {
  return `${board.statics.findIndex((s) => s.id === party.id) + 1}. ${party.name}`;
}
