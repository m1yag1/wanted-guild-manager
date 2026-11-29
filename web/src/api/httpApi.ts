import { ApiError, ConflictError, type Api } from "./api";
import type { Board } from "./types";

/** The real WGM API, on the same site as the page. The board is the one the
 * signed-in admin's link was for, so the event ID isn't needed. */
export class HttpApi implements Api {
  constructor(
    private readonly fetcher: typeof fetch = (...args) => fetch(...args),
    private readonly base = "/api",
  ) {}

  /** Swap the one-time token from the link for a session cookie. */
  async signIn(token: string): Promise<void> {
    await this.call("POST", "/session", { token });
  }

  async getBoard(_eventId: string): Promise<Board> {
    return (await this.call("GET", "/board")) as Board;
  }

  async saveBoard(_eventId: string, board: Board): Promise<Board> {
    const statics = board.statics.map(({ id, name, memberIds, locked }) => ({
      id,
      name,
      memberIds,
      locked,
    }));
    return (await this.call("PUT", "/board", { statics, version: board.version })) as Board;
  }

  async publish(_eventId: string): Promise<{ messageUrl: string }> {
    const { messageUrl } = (await this.call("POST", "/board/publish")) as { messageUrl: string };
    return { messageUrl };
  }

  private async call(method: string, path: string, body?: object): Promise<unknown> {
    const response = await this.fetcher(`${this.base}${path}`, {
      method,
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        ...(method === "GET" ? {} : { "X-WGM": "1" }),
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    if (response.status === 409) throw new ConflictError();
    if (!response.ok) {
      const detail = await response
        .json()
        .then((json: { detail?: string }) => json.detail)
        .catch(() => undefined);
      throw new ApiError(response.status, detail ?? `The server answered ${response.status}.`);
    }
    return response.status === 204 ? null : response.json();
  }
}
