import example from "./examples/board.json";
import publication from "./examples/publish.json";
import { ConflictError, type Api } from "./api";
import type { Board } from "./types";
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
export class FakeApi implements Api {
  private board: Board;
  constructor(seed: Board = example as Board) {
    this.board = clone(seed);
  }
  async getBoard(_eventId: string) {
    return clone(this.board);
  }
  async saveBoard(_eventId: string, board: Board) {
    if (board.version !== this.board.version) throw new ConflictError();
    this.board = clone({ ...board, version: board.version + 1 });
    return clone(this.board);
  }
  async publish(_eventId: string) {
    this.board = {
      ...this.board,
      publishedAt: new Date().toISOString(),
      changedSincePublish: false,
      version: this.board.version + 1,
    };
    return clone(publication);
  }
}
