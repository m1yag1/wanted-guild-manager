import { expect, type Locator } from "@playwright/test";
import { theButton, theChoice, theMember, theMenu, theShiver, type Place } from "./questions";
import type { Actor, Task } from "./screenplay";

export const openTheBuilder: Task = async (actor) => {
  await actor.page.goto("./");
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

/** Press and hold with a finger, then slide, as on a phone. Both ends must fit
 * on screen together, as a finger can't drag past the edge here. */
export const fingerDrag = (name: string, from: Place) => ({
  onto:
    (target: Place): Task =>
    async (actor) => {
      const page = actor.page;
      const cdp = await page.context().newCDPSession(page);
      const touch = (type: "touchStart" | "touchMove" | "touchEnd", x: number, y: number) =>
        cdp.send("Input.dispatchTouchEvent", {
          type,
          touchPoints: type === "touchEnd" ? [] : [{ x, y }],
        });
      const source = actor.sees(theMember(name, from));
      await source.evaluate((el) => el.scrollIntoView({ block: "start" }));
      await page.evaluate(() => window.scrollBy(0, -120)); // clear of the header
      const start = await centre(source);
      const end = await centre(dropTarget(actor, target));
      expect(end.y).toBeLessThan(page.viewportSize()!.height - 90); // above the bottom bar
      await touch("touchStart", start.x, start.y);
      await page.waitForTimeout(450); // the hold that starts a drag on touch
      for (let i = 1; i <= 10; i++)
        await touch(
          "touchMove",
          start.x + ((end.x - start.x) * i) / 10,
          start.y + ((end.y - start.y) * i) / 10,
        );
      await touch("touchEnd", end.x, end.y);
    },
});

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
