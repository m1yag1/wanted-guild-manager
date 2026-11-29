import { theMember, theShiver, theText } from "./questions";
import { expect, test } from "./screenplay";
import { addShiver, move } from "./tasks";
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

test.describe("signed in with a smoke link", () => {
  const secret = process.env["WGM_SMOKE_SECRET"] ?? "";
  test.skip(!secret, "set WGM_SMOKE_SECRET to sign in on a dev-mode server");
  // Each run seeds a test event in the test server: one browser is enough.
  test.skip(({ isMobile }) => isMobile, "runs once, on the desktop project");

  test("an admin's link opens the event's board, which saves", async ({ admin }) => {
    const made = await admin.sees(
      theResponseTo("POST", "/api/dev/builder-link", {}, { Authorization: `Bearer ${secret}` }),
    );
    expect(made.status(), await made.text()).toBe(201);
    const { url, eventId } = await made.json();
    const token = String(url).split("#t=")[1];

    const signIn = await admin.sees(
      theResponseTo("POST", "/api/session", { token }, { "X-WGM": "1" }),
    );
    expect(signIn.status()).toBe(204);
    const board = await (await admin.sees(theResponseTo("GET", "/api/board"))).json();
    expect(board.event.id).toBe(eventId);
    expect(board.event.title).toMatch(/^Busy roster · smoke \d\d:\d\d$/);
    const placeable = board.members.slice(0, 2).map((m: { userId: string }) => m.userId);

    const saved = await admin.request.put(`${site}/api/board`, {
      data: {
        statics: [{ id: "smoke", name: "Smoke", memberIds: placeable }],
        version: board.version,
      },
      headers: { "X-WGM": "1" },
    });
    expect(saved.status(), await saved.text()).toBe(200);
    expect((await saved.json()).statics[0].memberIds).toEqual(placeable);

    const again = await admin.request.put(`${site}/api/board`, {
      data: { statics: [], version: board.version },
      headers: { "X-WGM": "1" },
    });
    expect(again.status()).toBe(409); // a stale copy can't overwrite
  });

  test("an admin's link opens the real board in the browser, and changes are kept", async ({
    admin,
  }) => {
    const made = await admin.sees(
      theResponseTo("POST", "/api/dev/builder-link", {}, { Authorization: `Bearer ${secret}` }),
    );
    expect(made.status(), await made.text()).toBe(201);
    const { url } = await made.json();

    await admin.page.goto(url);
    await expect(admin.page.getByRole("heading", { name: /^Busy roster · smoke / })).toBeVisible();
    expect(admin.page.url()).not.toContain("#t="); // the token leaves the address bar
    await admin.attemptsTo(addShiver, move("Kael").to("Hammerhead"));
    await expect(admin.sees(theText("Saved"))).toBeVisible({ timeout: 10_000 });

    await admin.page.goto(`${site}/builder/`); // same session, fresh page
    await expect(admin.sees(theMember("Kael", theShiver("Hammerhead")))).toBeVisible();
  });
});
