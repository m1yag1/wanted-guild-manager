import type { Board } from "./types";
export class ConflictError extends Error {
  constructor() {
    super("Another admin changed this board");
    this.name = "ConflictError";
  }
}
export interface Api {
  getBoard(eventId: string): Promise<Board>;
  saveBoard(eventId: string, board: Board): Promise<Board>;
  publish(eventId: string): Promise<{ messageUrl: string }>;
}
