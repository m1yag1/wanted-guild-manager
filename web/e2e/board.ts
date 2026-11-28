import { expect, type Locator, type Page } from "@playwright/test";

/** Helpers for driving the builder the way an admin does. */
export class Board {
  constructor(readonly page: Page) {}

  async open() {
    await this.page.goto("./");
    await expect(this.page.getByRole("heading", { name: "Castle Siege" })).toBeVisible();
  }

  member(name: string, within?: Locator): Locator {
    return (within ?? this.page).getByRole("button", { name: new RegExp(`^${name},`) });
  }

  shiver(name: string): Locator {
    return this.page.getByRole("article", { name: `${name} shiver` });
  }

  get tray(): Locator {
    return this.page.getByRole("complementary");
  }

  /** The message at the bottom after a change ("Moved Kael to Tiger · Undo"). */
  get toast(): Locator {
    return this.page.locator(".toast-message");
  }

  get sheet(): Locator {
    return this.page.getByRole("dialog");
  }

  /** Tap a member and choose where they go in the menu. */
  async move(name: string, to: string) {
    await this.member(name).click();
    await this.sheet.getByRole("button", { name: `Move to ${to}` }).click();
  }

  /** Drag with a mouse, in small steps so the drag starts and finds its target. */
  async drag(source: Locator, target: Locator) {
    await source.scrollIntoViewIfNeeded();
    const from = await centre(source);
    await this.page.mouse.move(from.x, from.y);
    await this.page.mouse.down();
    await this.page.mouse.move(from.x + 12, from.y + 12, { steps: 4 });
    await target.scrollIntoViewIfNeeded();
    const to = await centre(target);
    await this.page.mouse.move(to.x, to.y, { steps: 12 });
    await this.page.mouse.up();
  }

  /** Drag with a finger: press and hold, then slide, as on a phone. Both ends
   * must fit on screen together, as a finger can't drag past the edge here. */
  async touchDrag(source: Locator, target: Locator) {
    const cdp = await this.page.context().newCDPSession(this.page);
    const touch = (type: "touchStart" | "touchMove" | "touchEnd", x: number, y: number) =>
      cdp.send("Input.dispatchTouchEvent", {
        type,
        touchPoints: type === "touchEnd" ? [] : [{ x, y }],
      });
    await source.evaluate((el) => el.scrollIntoView({ block: "start" }));
    await this.page.evaluate(() => window.scrollBy(0, -120)); // clear of the header
    const from = await centre(source);
    const to = await centre(target);
    expect(to.y).toBeLessThan(this.page.viewportSize()!.height - 90); // above the bottom bar
    await touch("touchStart", from.x, from.y);
    await this.page.waitForTimeout(450); // the hold that starts a drag on touch
    for (let i = 1; i <= 10; i++)
      await touch(
        "touchMove",
        from.x + ((to.x - from.x) * i) / 10,
        from.y + ((to.y - from.y) * i) / 10,
      );
    await touch("touchEnd", to.x, to.y);
  }

  /** Fails if anything makes the page scroll sideways. */
  async expectNoSidewaysScroll() {
    const overflow = await this.page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  }

  /** Fails if the open sheet is not fully on screen. */
  async expectSheetOnScreen() {
    const box = await this.sheet.boundingBox();
    const view = this.page.viewportSize();
    expect(box && view).toBeTruthy();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.y).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(view!.width + 1);
    expect(box!.y + box!.height).toBeLessThanOrEqual(view!.height + 1);
  }
}

async function centre(locator: Locator) {
  const box = await locator.boundingBox();
  if (!box) throw new Error("Element is not visible");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}
