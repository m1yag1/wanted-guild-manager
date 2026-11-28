export type Role = "Tank" | "Healer" | "DPS";
export interface Member {
  userId: string;
  name: string;
  role: Role;
  className: string | null;
  status: "attending" | "tentative";
  withdrawn: boolean;
}
export interface Static {
  id: string;
  name: string;
  memberIds: string[];
  /** A finished shiver: nobody moves in or out until it's unlocked. */
  locked: boolean;
}
export interface Board {
  event: { id: string; title: string; type: string; startsAt: string };
  members: Member[];
  statics: Static[];
  version: number;
  publishedAt: string | null;
  changedSincePublish: boolean;
}
