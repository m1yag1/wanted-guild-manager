import type { Board } from "./types";
export class ConflictError extends Error {
  constructor() {
    super("Another admin changed this board");
    this.name = "ConflictError";
  }
}
/** The API refused the request; the message is the server's, for the admin. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
export interface Api {
  getBoard(eventId: string): Promise<Board>;
  saveBoard(eventId: string, board: Board): Promise<Board>;
  publish(eventId: string): Promise<{ messageUrl: string }>;
}
