import { describe, expect, it } from "vitest";
import { FakeApi } from "./fakeApi";
import { HttpApi } from "./httpApi";
import { isDemo, startApi } from "./start";

const at = (url: string) => {
  const { pathname, search, hash } = new URL(url, "https://wgm.test");
  return { pathname, search, hash };
};

function server(status = 204) {
  const calls: string[] = [];
  const http = new HttpApi((async (url: string) => {
    calls.push(String(url));
    return new Response(null, { status });
  }) as unknown as typeof fetch);
  return { calls, http };
}

function history() {
  const urls: string[] = [];
  return {
    urls,
    replaceState: (_: unknown, __: string, url?: string | URL | null) => urls.push(String(url)),
  };
}

describe("startApi", () => {
  it("uses sample data on /demo or with ?demo", () => {
    expect(isDemo(at("/demo/"))).toBe(true);
    expect(isDemo(at("/builder/?demo"))).toBe(true);
    expect(isDemo(at("/builder/"))).toBe(false);
  });

  it("signs in with the link's token and clears it from the address bar", async () => {
    const { calls, http } = server();
    const h = history();

    const api = await startApi(at("/builder/#t=abc"), h, http);

    expect(api).toBe(http);
    expect(calls).toEqual(["/api/session"]);
    expect(h.urls).toEqual(["/builder/"]);
  });

  it("goes on to the board when the link was already used", async () => {
    const { http } = server(401);

    expect(await startApi(at("/builder/#t=old"), history(), http)).toBe(http);
  });

  it("without a token, uses the session it already has", async () => {
    const { calls, http } = server();
    const h = history();

    await startApi(at("/builder/"), h, http);

    expect(calls).toEqual([]);
    expect(h.urls).toEqual([]);
  });

  it("gives the demo its own sample data", async () => {
    expect(await startApi(at("/demo/"), history())).toBeInstanceOf(FakeApi);
  });
});
