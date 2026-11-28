import { expect, test } from "@playwright/test";
import { Board } from "./board";

let board: Board;
test.beforeEach(async ({ page }) => {
  board = new Board(page);
  await board.open();
});

test.describe("moving members by tapping", () => {
  test("a tray member goes to the shiver picked in the menu, and autosaves", async () => {
    await board.member("Brutus").click();
    await board.expectSheetOnScreen();
    await expect(board.sheet).toContainText("Unassigned");
    await expect(board.sheet.getByRole("button", { name: "Move to Hammerhead" })).toBeDisabled();
    await board.sheet.getByRole("button", { name: "Move to Mako" }).click();

    await expect(board.member("Brutus", board.shiver("Mako"))).toBeVisible();
    await expect(board.toast).toContainText("Moved Brutus to Mako");
    await expect(board.page.getByText("Saving...")).toBeVisible();
    await expect(board.page.getByText("Saved", { exact: true })).toBeVisible();
  });

  test("the menu puts shivers needing the member's role first and leaves out their own", async () => {
    await board.member("Aegis").click();
    const choices = board.sheet.getByRole("button", { name: /^Move to/ });
    await expect(choices).toHaveCount(2);
    await expect(choices.first()).toHaveAccessibleName("Move to Tiger");
    await expect(choices.first()).toContainText("Needs Tank");
  });

  test("a placed member goes back to the tray", async () => {
    await board.member("Aegis").click();
    await board.sheet.getByRole("button", { name: "Back to tray" }).click();
    await expect(board.member("Aegis", board.tray)).toBeVisible();
    await expect(board.shiver("Hammerhead")).toContainText("Tank needed");
  });

  test("undo puts the member back where they were", async () => {
    await board.move("Kael", "Tiger");
    await board.page.getByRole("button", { name: "Undo" }).click();
    await expect(board.member("Kael", board.shiver("Hammerhead"))).toBeVisible();
    await expect(board.shiver("Hammerhead")).toContainText("Ready for battle");
  });

  test("closing the menu changes nothing", async () => {
    await board.member("Brutus").click();
    await board.page.keyboard.press("Escape");
    await expect(board.sheet).toBeHidden();
    await expect(board.member("Brutus", board.tray)).toBeVisible();
  });
});

test.describe("filling an empty slot", () => {
  test("lists that role's unassigned members first and places the one tapped", async () => {
    await board.shiver("Tiger").getByRole("button", { name: "Pick a Healer for Tiger" }).click();
    await board.expectSheetOnScreen();
    await expect(board.sheet).toContainText("2 unassigned Healer");
    const first = board.sheet.getByRole("button").filter({ hasText: /Oracle|Seeker/ });
    await expect(first).toHaveCount(2);
    await board.member("Solstice", board.sheet).click();
    await expect(board.member("Solstice", board.shiver("Tiger"))).toBeVisible();
    await expect(board.shiver("Tiger")).toContainText("Healer 1/1");
  });

  test("never offers members who withdrew or are already placed", async () => {
    await board.shiver("Tiger").getByRole("button", { name: "Pick a Tank for Tiger" }).click();
    await expect(board.member("Wraith", board.sheet)).toHaveCount(0);
    await expect(board.member("Aegis", board.sheet)).toHaveCount(0);
  });
});

test.describe("rules that refuse a move", () => {
  test("a full shiver can't be picked", async () => {
    await board.member("Brutus").click();
    await expect(board.sheet.getByRole("button", { name: "Move to Hammerhead" })).toContainText(
      "Full",
    );
  });

  test("a member who withdrew can't be placed", async () => {
    await expect(board.member("Wraith")).toBeDisabled(); // marked for screen readers too
    await board.member("Wraith").click({ force: true });
    await expect(board.sheet).toBeHidden();
    await expect(board.toast).toContainText("no longer signed up");
  });

  test("a locked shiver keeps its members until it's unlocked", async () => {
    const mako = board.shiver("Mako");
    await mako.getByRole("button", { name: "Lock Mako" }).click();
    await expect(mako.getByRole("list")).toContainText("Ironclad");
    await expect(board.member("Ironclad", mako)).toHaveCount(0); // compact, not tappable
    await expect(mako.getByRole("button", { name: "Delete Mako" })).toHaveCount(0);

    await board.member("Brutus").click();
    await expect(board.sheet.getByRole("button", { name: "Move to Mako" })).toBeDisabled();
    await board.page.keyboard.press("Escape");

    await mako.getByRole("button", { name: "Unlock Mako" }).click();
    await board.move("Brutus", "Mako");
    await expect(board.member("Brutus", mako)).toBeVisible();
  });
});

test.describe("dragging", () => {
  test("a member dragged onto a shiver joins it", async ({ isMobile }) => {
    test.skip(isMobile, "phones drag with a finger; see the touch test");
    await board.drag(board.member("Brutus"), board.shiver("Tiger"));
    await expect(board.member("Brutus", board.shiver("Tiger"))).toBeVisible();
  });

  test("a member dragged onto the tray leaves their shiver", async ({ isMobile }) => {
    test.skip(isMobile, "phones drag with a finger; see the touch test");
    await board.drag(board.member("Zephyr"), board.tray.getByRole("heading"));
    await expect(board.member("Zephyr", board.tray)).toBeVisible();
  });

  test("dropping on a full shiver is refused with a message", async ({ isMobile }) => {
    test.skip(isMobile, "phones drag with a finger; see the touch test");
    await board.drag(board.member("Brutus"), board.shiver("Hammerhead"));
    await expect(board.toast).toContainText("This shiver is full (6/6)");
    await expect(board.member("Brutus", board.tray)).toBeVisible();
  });

  test("dropping on a locked shiver does nothing", async ({ isMobile }) => {
    test.skip(isMobile, "phones drag with a finger; see the touch test");
    await board.shiver("Tiger").getByRole("button", { name: "Lock Tiger" }).click();
    await board.drag(board.member("Brutus"), board.shiver("Tiger"));
    await expect(board.member("Brutus", board.tray)).toBeVisible();
  });

  test("press, hold and slide moves a member on a phone", async ({ isMobile }) => {
    test.skip(!isMobile, "touch only");
    const mako = board.shiver("Mako");
    await board.touchDrag(board.member("Vex", mako), board.shiver("Tiger").getByRole("textbox"));
    await expect(board.member("Vex", board.shiver("Tiger"))).toBeVisible();
    await expect(board.sheet).toBeHidden(); // a drag, not a tap
  });

  test("a quick tap on a phone opens the menu instead of dragging", async ({ isMobile }) => {
    test.skip(!isMobile, "touch only");
    await board.member("Brutus").tap();
    await expect(board.sheet).toBeVisible();
  });
});

test.describe("managing shivers", () => {
  test("a new shiver gets the next shark name", async () => {
    await board.page.getByRole("button", { name: "New shiver" }).first().click();
    await expect(board.shiver("Bull")).toBeVisible();
  });

  test("deleting a shiver returns its members to the tray", async () => {
    await board.shiver("Tiger").getByRole("button", { name: "Delete Tiger" }).click();
    await expect(board.shiver("Tiger")).toHaveCount(0);
    await expect(board.member("Sable", board.tray)).toBeVisible();
    await expect(board.member("Draven", board.tray)).toBeVisible();
  });

  test("a shiver can be renamed", async () => {
    const name = board.page.getByRole("textbox", { name: "Rename Tiger" });
    await name.fill("Great White");
    await expect(board.shiver("Great White")).toBeVisible();
  });
});

test.describe("publishing", () => {
  test("lists warnings, publishes, then flags later changes", async () => {
    await board.page.getByRole("button", { name: /^Publish/ }).click();
    await board.expectSheetOnScreen();
    await expect(board.sheet).toContainText("Tiger: No tank");
    await board.sheet.getByRole("button", { name: "Confirm publish" }).click();
    await expect(board.page.getByRole("link", { name: "View Discord message" })).toBeVisible();
    await expect(board.page.getByText("Published", { exact: true })).toBeVisible();

    await board.page.getByRole("button", { name: "Dismiss notification" }).click();
    await board.move("Brutus", "Tiger");
    await expect(board.page.getByText("Changed since publish")).toBeVisible();
  });
});

test.describe("layout", () => {
  test("nothing scrolls sideways, even at 360px", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await board.expectNoSidewaysScroll();
    await board.member("Brutus").click();
    await board.expectSheetOnScreen();
  });

  test("every member shows a class or 'No class', and tentative members are marked", async () => {
    await expect(board.member("Morrigan")).toContainText("No class");
    await expect(board.member("Ghost")).toContainText("Tentative");
  });
});
