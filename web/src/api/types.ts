// The board as the WGM API sends it (see src/wgm/domain/builder/schemas.py).
// The example JSON in ./examples is checked against the API by pytest.
export type Role = "Tank" | "Healer" | "DPS";
export type Status = "attending" | "tentative" | "not_attending";
export interface Member {
  userId: string;
  name: string;
  /** Null only for someone who withdrew and has no role left. */
  role: Role | null;
  className: string | null;
  /** For withdrawn members, their last answer, if any. */
  status: Status | null;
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
  event: {
    id: string;
    title: string;
    type: string;
    startsAt: string;
    /** waiting: not posted yet, so nobody can sign up. */
    signups: "waiting" | "open" | "closed";
  };
  members: Member[];
  statics: Static[];
  version: number;
  publishedAt: string | null;
  changedSincePublish: boolean;
}
