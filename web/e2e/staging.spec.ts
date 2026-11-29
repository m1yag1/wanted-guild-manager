import { expect, test } from "./screenplay";
import type { Question } from "./screenplay";
import type { APIResponse } from "@playwright/test";

/**
 * Smoke checks against a live server (WGM_SITE): it's up, serves the page with
 * the right caching, and keeps the board closed to anyone not signed in.
 * The rest of the suite runs against the same server's /demo page.
 */
const site = process.env["WGM_SITE"]?.replace(/\/$/, "") ?? "";
test.skip(!site, "set WGM_SITE to run against a live server");
test.describe.configure({ mode: "parallel" });

const theResponseTo =
  (
    method: "GET" | "POST",
    path: string,
    body?: object,
    headers: Record<string, string> = {},
  ): Question<Promise<APIResponse>> =>
  (actor) =>
    actor.request.fetch(`${site}${path}`, { method, data: body, headers, maxRedirects: 0 });

test("the app answers its health check", async ({ admin }) => {
  const ping = await admin.sees(theResponseTo("GET", "/ping"));

  expect(ping.status()).toBe(200);
  expect(await ping.json()).toEqual({ message: "pong!" });
});

test("the builder and demo pages are always rechecked, their files kept", async ({ admin }) => {
  for (const path of ["/builder/", "/demo/"]) {
    const page = await admin.sees(theResponseTo("GET", path));
    expect(page.status(), path).toBe(200);
    expect(page.headers()["cache-control"], path).toBe("no-cache");
  }
  const html = await (await admin.sees(theResponseTo("GET", "/builder/"))).text();
  const script = html.match(/\/builder\/assets\/[^"]+\.js/)?.[0];
  expect(script).toBeTruthy();
  const asset = await admin.sees(theResponseTo("GET", script!));
  expect(asset.status()).toBe(200);
  expect(asset.headers()["cache-control"]).toContain("immutable");
});

test("plain http is sent to https", async ({ admin }) => {
  const insecure = await admin.request.fetch(`${site.replace(/^https:/, "http:")}/demo/`, {
    maxRedirects: 0,
  });

  expect(insecure.status()).toBe(301);
  expect(insecure.headers()["location"]).toMatch(/^https:\/\//);
});

test("the board is closed to anyone not signed in", async ({ admin }) => {
  const board = await admin.sees(theResponseTo("GET", "/api/board"));
  const noHeader = await admin.sees(theResponseTo("POST", "/api/session", { token: "x" }));
  const badLink = await admin.sees(
    theResponseTo("POST", "/api/session", { token: "made-up" }, { "X-WGM": "1" }),
  );

  expect(board.status()).toBe(401);
  expect((await board.json()).detail).toContain("/wgm static build");
  expect(noHeader.status()).toBe(403);
  expect(badLink.status()).toBe(401);
  expect((await badLink.json()).detail).toContain("isn't valid");
});
