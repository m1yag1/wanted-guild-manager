import { describe, expect, it } from "vitest";
import example from "./examples/board.json";
import { ApiError, ConflictError } from "./api";
import { HttpApi } from "./httpApi";
import type { Board } from "./types";

type Call = { url: string; init: RequestInit };

/** A stand-in server: records requests and answers from a list. */
function fakeServer(...answers: Array<[number, unknown]>) {
  const calls: Call[] = [];
  const fetcher = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    const [status, body] = answers.shift() ?? [500, { detail: "no answer" }];
    return new Response(body === null ? null : JSON.stringify(body), { status });
  }) as unknown as typeof fetch;
  return { calls, api: new HttpApi(fetcher) };
}

const board = example as Board;
const headers = (call: Call) => call.init.headers as Record<string, string>;

describe("HttpApi", () => {
  it("signs in with the link's token, then loads the board", async () => {
    const { calls, api } = fakeServer([204, null], [200, board]);

    await api.signIn("tok");
    const loaded = await api.getBoard("ignored");

    expect(calls.map((c) => [c.init.method, c.url])).toEqual([
      ["POST", "/api/session"],
      ["GET", "/api/board"],
    ]);
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ token: "tok" });
    expect(headers(calls[0]!)["X-WGM"]).toBe("1");
    expect(headers(calls[1]!)["X-WGM"]).toBeUndefined();
    expect(calls[1]!.init.credentials).toBe("same-origin");
    expect(loaded.event.title).toBe("Castle Siege");
  });

  it("saves only the statics and the version it started from", async () => {
    const { calls, api } = fakeServer([200, { ...board, version: 8 }]);

    const saved = await api.saveBoard("x", { ...board, version: 7 });

    expect(calls[0]!.init.method).toBe("PUT");
    const sent = JSON.parse(String(calls[0]!.init.body));
    expect(Object.keys(sent)).toEqual(["statics", "version"]);
    expect(sent.version).toBe(7);
    expect(sent.statics[0]).toEqual({
      id: "s1",
      name: "Hammerhead",
      memberIds: ["m1", "m4", "m8", "m9", "m10", "m11"],
      locked: false,
    });
    expect(saved.version).toBe(8);
  });

  it("publishes and returns the Discord link", async () => {
    const { calls, api } = fakeServer([201, { messageUrl: "https://discord.com/x", board }]);

    expect(await api.publish("x")).toEqual({ messageUrl: "https://discord.com/x" });
    expect(calls[0]!.url).toBe("/api/board/publish");
  });

  it("turns a 409 into a conflict and other refusals into the server's message", async () => {
    const { api } = fakeServer(
      [409, { detail: "Another admin changed this board." }],
      [401, { detail: "This link has expired." }],
      [500, "not json"],
      [502, null],
    );

    await expect(api.saveBoard("x", board)).rejects.toBeInstanceOf(ConflictError);
    await expect(api.signIn("old")).rejects.toEqual(new ApiError(401, "This link has expired."));
    await expect(api.getBoard("x")).rejects.toThrow("The server answered 500.");
    await expect(api.getBoard("x")).rejects.toThrow("The server answered 502.");
  });

  it("uses the browser's fetch by default", async () => {
    // No server in the tests: the real fetch is reached and fails.
    await expect(new HttpApi().getBoard("x")).rejects.toThrow();
  });
});
