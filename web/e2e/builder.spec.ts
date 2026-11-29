import {
  sidewaysScroll,
  theButton,
  theChoice,
  theChoices,
  theMember,
  theMenu,
  theMenuFitsOnScreen,
  theMessage,
  theShiver,
  theText,
  theTray,
} from "./questions";
import { expect, test } from "./screenplay";
import {
  addShiver,
  choose,
  closeTheMenu,
  confirmPublishing,
  deleteShiver,
  dismissTheMessage,
  drag,
  fingerDrag,
  lock,
  move,
  openSlot,
  openTheBuilder,
  rename,
  sendBackToTray,
  startPublishing,
  tapMember,
  tryToTap,
  undo,
  unlock,
  useAScreenOf,
} from "./tasks";

test.beforeEach(async ({ admin }) => {
  await admin.attemptsTo(openTheBuilder);
});

test.describe("moving members by tapping", () => {
  test("a tray member goes to the shiver picked in the menu, and autosaves", async ({ admin }) => {
    await admin.attemptsTo(tapMember("Brutus"));
    expect(await admin.sees(theMenuFitsOnScreen)).toBe(true);
    await expect(admin.sees(theMenu)).toContainText("Unassigned");
    await expect(admin.sees(theChoice("Hammerhead"))).toBeDisabled();

    await admin.attemptsTo(choose("Mako"));

    await expect(admin.sees(theMember("Brutus", theShiver("Mako")))).toBeVisible();
    await expect(admin.sees(theMessage)).toContainText("Moved Brutus to Mako");
    await expect(admin.sees(theText("Saving..."))).toBeVisible();
    await expect(admin.sees(theText("Saved"))).toBeVisible();
  });

  test("the menu puts shivers needing the member's role first and leaves out their own", async ({
    admin,
  }) => {
    await admin.attemptsTo(tapMember("Aegis"));

    await expect(admin.sees(theChoices)).toHaveCount(2);
    await expect(admin.sees(theChoices).first()).toHaveAccessibleName("Move to Tiger");
    await expect(admin.sees(theChoices).first()).toContainText("3. Tiger");
    await expect(admin.sees(theChoices).first()).toContainText("Needs Tank");
  });

  test("a placed member goes back to the tray", async ({ admin }) => {
    await admin.attemptsTo(sendBackToTray("Aegis"));

    await expect(admin.sees(theMember("Aegis", theTray))).toBeVisible();
    await expect(admin.sees(theShiver("Hammerhead"))).toContainText("Tank needed");
  });

  test("undo puts the member back where they were", async ({ admin }) => {
    await admin.attemptsTo(move("Kael").to("Tiger"), undo);

    await expect(admin.sees(theMember("Kael", theShiver("Hammerhead")))).toBeVisible();
    await expect(admin.sees(theShiver("Hammerhead"))).toContainText("Ready for battle");
  });

  test("closing the menu changes nothing", async ({ admin }) => {
    await admin.attemptsTo(tapMember("Brutus"), closeTheMenu);

    await expect(admin.sees(theMember("Brutus", theTray))).toBeVisible();
  });
});

test.describe("filling an empty slot", () => {
  test("lists that role's unassigned members first and places the one tapped", async ({
    admin,
  }) => {
    await admin.attemptsTo(openSlot("Healer").in("Tiger"));
    expect(await admin.sees(theMenuFitsOnScreen)).toBe(true);
    await expect(admin.sees(theMenu)).toContainText("2 unassigned Healer");

    await admin.attemptsTo(tapMember("Solstice", theMenu));

    await expect(admin.sees(theMember("Solstice", theShiver("Tiger")))).toBeVisible();
    await expect(admin.sees(theShiver("Tiger"))).toContainText("Healer 1/1");
  });

  test("never offers members who withdrew or are already placed", async ({ admin }) => {
    await admin.attemptsTo(openSlot("Tank").in("Tiger"));

    await expect(admin.sees(theMember("Wraith", theMenu))).toHaveCount(0);
    await expect(admin.sees(theMember("Aegis", theMenu))).toHaveCount(0);
  });
});

test.describe("rules that refuse a move", () => {
  test("a full shiver can't be picked", async ({ admin }) => {
    await admin.attemptsTo(tapMember("Brutus"));

    await expect(admin.sees(theChoice("Hammerhead"))).toContainText("Full");
    await expect(admin.sees(theChoice("Hammerhead"))).toBeDisabled();
  });

  test("a member who withdrew can't be placed", async ({ admin }) => {
    await expect(admin.sees(theMember("Wraith"))).toBeDisabled(); // for screen readers too

    await admin.attemptsTo(tryToTap("Wraith"));

    await expect(admin.sees(theMenu)).toBeHidden();
    await expect(admin.sees(theMessage)).toContainText("no longer signed up");
  });

  test("a locked shiver keeps its members until it's unlocked", async ({ admin }) => {
    await admin.attemptsTo(lock("Mako"));

    const mako = theShiver("Mako");
    await expect(admin.sees(mako).getByRole("list")).toContainText("Ironclad");
    await expect(admin.sees(theMember("Ironclad", mako))).toHaveCount(0); // compact, not tappable
    await expect(admin.sees(theButton("Delete Mako", mako))).toHaveCount(0);

    await admin.attemptsTo(tapMember("Brutus"));
    await expect(admin.sees(theChoice("Mako"))).toBeDisabled();

    await admin.attemptsTo(closeTheMenu, unlock("Mako"), move("Brutus").to("Mako"));
    await expect(admin.sees(theMember("Brutus", mako))).toBeVisible();
  });
});

test.describe("dragging with a mouse", () => {
  test.skip(({ isMobile }) => isMobile, "phones drag with a finger");

  test("a member dragged from the tray onto a shiver joins it", async ({ admin }) => {
    await admin.attemptsTo(drag("Brutus", theTray).onto(theShiver("Tiger")));

    await expect(admin.sees(theMember("Brutus", theShiver("Tiger")))).toBeVisible();
  });

  test("a member dropped on the tray leaves their shiver", async ({ admin }) => {
    await admin.attemptsTo(drag("Zephyr").onto(theTray));

    await expect(admin.sees(theMember("Zephyr", theTray))).toBeVisible();
  });

  test("dropping on a full shiver is refused with a message", async ({ admin }) => {
    await admin.attemptsTo(drag("Brutus").onto(theShiver("Hammerhead")));

    await expect(admin.sees(theMessage)).toContainText("This shiver is full (6/6)");
    await expect(admin.sees(theMember("Brutus", theTray))).toBeVisible();
  });

  test("dropping on a locked shiver does nothing", async ({ admin }) => {
    await admin.attemptsTo(lock("Tiger"), drag("Brutus").onto(theShiver("Tiger")));

    await expect(admin.sees(theMember("Brutus", theTray))).toBeVisible();
  });
});

test.describe("dragging with a finger", () => {
  test.skip(({ isMobile }) => !isMobile, "touch only");

  test("press, hold and slide moves a member", async ({ admin }) => {
    await admin.attemptsTo(fingerDrag("Vex", theShiver("Mako")).onto(theShiver("Tiger")));

    await expect(admin.sees(theMember("Vex", theShiver("Tiger")))).toBeVisible();
    await expect(admin.sees(theMenu)).toBeHidden(); // a drag, not a tap
  });

  test("press, hold and slide moves a member out of the tray", async ({ admin }) => {
    await admin.attemptsTo(fingerDrag("Elowen", theTray).onto(theShiver("Mako")));

    await expect(admin.sees(theMember("Elowen", theShiver("Mako")))).toBeVisible();
  });

  test("sliding a tray member onto a full shiver is refused", async ({ admin }) => {
    await admin.attemptsTo(fingerDrag("Elowen", theTray).onto(theShiver("Hammerhead")));

    await expect(admin.sees(theMessage)).toContainText("This shiver is full (6/6)");
    await expect(admin.sees(theMember("Elowen", theTray))).toBeVisible();
  });

  test("a quick tap opens the menu instead of dragging", async ({ admin }) => {
    await admin.sees(theMember("Brutus")).tap();

    await expect(admin.sees(theMenu)).toBeVisible();
  });
});

test.describe("managing shivers", () => {
  test("a new shiver gets the next shark name", async ({ admin }) => {
    await admin.attemptsTo(addShiver);

    await expect(admin.sees(theShiver("Bull"))).toBeVisible();
  });

  test("deleting a shiver returns its members to the tray", async ({ admin }) => {
    await admin.attemptsTo(deleteShiver("Tiger"));

    await expect(admin.sees(theShiver("Tiger"))).toHaveCount(0);
    await expect(admin.sees(theMember("Sable", theTray))).toBeVisible();
    await expect(admin.sees(theMember("Draven", theTray))).toBeVisible();
  });

  test("a shiver can be renamed", async ({ admin }) => {
    await admin.attemptsTo(rename("Tiger").to("Great White"));

    await expect(admin.sees(theShiver("Great White"))).toBeVisible();
  });
});

test.describe("publishing", () => {
  test("lists warnings, publishes, then flags later changes", async ({ admin }) => {
    await admin.attemptsTo(startPublishing);
    expect(await admin.sees(theMenuFitsOnScreen)).toBe(true);
    await expect(admin.sees(theMenu)).toContainText("Tiger: No tank");

    await admin.attemptsTo(confirmPublishing);
    await expect(admin.page.getByRole("link", { name: "View Discord message" })).toBeVisible();
    await expect(admin.sees(theText("Published"))).toBeVisible();

    await admin.attemptsTo(dismissTheMessage, move("Brutus").to("Tiger"));
    await expect(admin.sees(theText("Changed since publish"))).toBeVisible();
  });
});

test.describe("layout", () => {
  test("nothing scrolls sideways, even at 360px", async ({ admin }) => {
    await admin.attemptsTo(useAScreenOf(360, 740));
    expect(await admin.sees(sidewaysScroll)).toBeLessThanOrEqual(0);

    await admin.attemptsTo(tapMember("Brutus"));
    expect(await admin.sees(theMenuFitsOnScreen)).toBe(true);
  });

  test("every member shows a class or 'No class', and tentative members are marked", async ({
    admin,
  }) => {
    await expect(admin.sees(theMember("Morrigan"))).toContainText("No class");
    await expect(admin.sees(theMember("Ghost"))).toContainText("Tentative");
  });
});
