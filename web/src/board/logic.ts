import type { Board, Role, Static } from "@/api/types";
export const roles: Role[] = ["Tank", "Healer", "DPS"];
export const targets: Record<Role, number> = { Tank: 1, Healer: 1, DPS: 4 };
export const species = ["Hammerhead", "Mako", "Tiger", "Bull", "Thresher", "Reef"];
export function balance(board: Board, party: Static): Record<Role, number> {
  const counts = { Tank: 0, Healer: 0, DPS: 0 };
  for (const id of party.memberIds) {
    const member = board.members.find((m) => m.userId === id);
    if (member) counts[member.role]++;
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
  if (party.memberIds.length < 6) result.push(`${6 - party.memberIds.length} open slots`);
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
