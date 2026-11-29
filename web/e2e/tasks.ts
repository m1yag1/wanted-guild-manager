import { expect, type Locator } from "@playwright/test";
import { theButton, theChoice, theMember, theMenu, theShiver, type Place } from "./questions";
import type { Actor, Task } from "./screenplay";

/** The page on sample data: /demo on a live server, ?demo locally. */
export const openTheBuilder: Task = async (actor) => {
  await actor.page.goto("./?demo");
  await expect(actor.page.getByRole("heading", { name: "Castle Siege" })).toBeVisible();
};

export const tapMember =
  (name: string, place?: Place): Task =>
  async (actor) => {
    await actor.sees(theMember(name, place)).click();
  };

/** Tap a member the page marks as unavailable, as a person still can. */
export const tryToTap =
  (name: string): Task =>
  async (actor) => {
    await actor.sees(theMember(name)).click({ force: true });
  };

/** In the open menu, pick the shiver to move to. */
export const choose =
  (shiver: string): Task =>
  async (actor) => {
    await actor.sees(theChoice(shiver)).click();
  };

/** Tap a member, then pick a shiver in the menu. */
export const move = (name: string) => ({
  to:
    (shiver: string): Task =>
    async (actor) => {
      await actor.attemptsTo(tapMember(name), choose(shiver));
    },
});

export const sendBackToTray =
  (name: string): Task =>
  async (actor) => {
    await actor.attemptsTo(tapMember(name));
    await actor.sees(theButton("Back to tray", theMenu)).click();
  };

export const closeTheMenu: Task = async (actor) => {
  await actor.page.keyboard.press("Escape");
  await expect(actor.sees(theMenu)).toBeHidden();
};

export const undo: Task = async (actor) => {
  await actor.sees(theButton("Undo")).click();
};

export const dismissTheMessage: Task = async (actor) => {
  await actor.sees(theButton("Dismiss notification")).click();
};

/** Tap an empty "<role> needed" slot to see who could fill it. */
export const openSlot = (role: string) => ({
  in:
    (shiver: string): Task =>
    async (actor) => {
      await actor.sees(theButton(`Pick a ${role} for ${shiver}`, theShiver(shiver))).click();
    },
});

export const lock =
  (shiver: string): Task =>
  async (actor) => {
    await actor.sees(theButton(`Lock ${shiver}`, theShiver(shiver))).click();
  };

export const unlock =
  (shiver: string): Task =>
  async (actor) => {
    await actor.sees(theButton(`Unlock ${shiver}`, theShiver(shiver))).click();
  };

export const addShiver: Task = async (actor) => {
  await actor.sees(theButton("New shiver")).first().click();
};

export const deleteShiver =
  (shiver: string): Task =>
  async (actor) => {
    await actor.sees(theButton(`Delete ${shiver}`, theShiver(shiver))).click();
  };

export const rename = (shiver: string) => ({
  to:
    (name: string): Task =>
    async (actor) => {
      await actor.page.getByRole("textbox", { name: `Rename ${shiver}` }).fill(name);
    },
});

export const startPublishing: Task = async (actor) => {
  await actor.sees(theButton(/^Publish/)).click();
};

export const confirmPublishing: Task = async (actor) => {
  await actor.sees(theButton("Confirm publish", theMenu)).click();
};

export const useAScreenOf =
  (width: number, height: number): Task =>
  async (actor) => {
    await actor.page.setViewportSize({ width, height });
  };

/** Drag with a mouse, in small steps so the drag starts and finds its target. */
export const drag = (name: string, from?: Place) => ({
  onto:
    (target: Place): Task =>
    async (actor) => {
      const page = actor.page;
      const source = actor.sees(theMember(name, from));
      await source.scrollIntoViewIfNeeded();
      const start = await centre(source);
      await page.mouse.move(start.x, start.y);
      await page.mouse.down();
      await page.mouse.move(start.x + 12, start.y + 12, { steps: 4 });
      const dropZone = dropTarget(actor, target);
      await dropZone.scrollIntoViewIfNeeded();
      const end = await centre(dropZone);
      await page.mouse.move(end.x, end.y, { steps: 12 });
      await page.mouse.up();
    },
});

/** Press and hold with a finger, then slide, as on a phone. A target off
 * screen is reached the way a person does it: hold near the bottom edge while
 * the page scrolls, then slide onto it. */
export const fingerDrag = (name: string, from: Place) => ({
  onto:
    (target: Place): Task =>
    async (actor) => {
      const page = actor.page;
      const height = page.viewportSize()!.height;
      const cdp = await page.context().newCDPSession(page);
      const touch = (type: "touchStart" | "touchMove" | "touchEnd", x: number, y: number) =>
        cdp.send("Input.dispatchTouchEvent", {
          type,
          touchPoints: type === "touchEnd" ? [] : [{ x, y }],
        });
      const slide = async (a: Point, b: Point) => {
        for (let i = 1; i <= 10; i++)
          await touch("touchMove", a.x + ((b.x - a.x) * i) / 10, a.y + ((b.y - a.y) * i) / 10);
        return b;
      };
      const source = actor.sees(theMember(name, from));
      await source.evaluate((el) => el.scrollIntoView({ block: "center" }));
      let at = await centre(source);
      await touch("touchStart", at.x, at.y);
      await page.waitForTimeout(450); // the hold that starts a drag on touch
      const dropZone = dropTarget(actor, target);
      const reachable = async () => {
        const end = await centre(dropZone);
        return end.y > 80 && end.y < height - 120 ? end : null;
      };
      let end = await reachable();
      if (!end) at = await slide(at, { x: at.x, y: height - 40 }); // near the edge
      for (let waited = 0; !end && waited < 8000; waited += 100) {
        await touch("touchMove", at.x, at.y); // keep holding while the page scrolls
        await page.waitForTimeout(100);
        end = await reachable();
      }
      if (!end) throw new Error("The page never scrolled the target into reach");
      at = await slide(at, end);
      // The page may still be scrolling: follow the target until it stays put,
      // as a person's finger would, then let go.
      for (let tries = 0; tries < 10; tries++) {
        await page.waitForTimeout(150);
        const now = await centre(dropZone);
        if (Math.abs(now.x - at.x) < 4 && Math.abs(now.y - at.y) < 4) break;
        at = await slide(at, now);
      }
      await touch("touchEnd", at.x, at.y);
    },
});

type Point = { x: number; y: number };

/** A spot to drop on: a shiver's name, or the tray's heading. */
function dropTarget(actor: Actor, place: Place): Locator {
  const area = actor.sees(place);
  return area.getByRole("textbox").or(area.getByRole("heading")).first();
}

async function centre(locator: Locator) {
  const box = await locator.boundingBox();
  if (!box) throw new Error("Element is not visible");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}
