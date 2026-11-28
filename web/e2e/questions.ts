import type { Locator } from "@playwright/test";
import type { Question } from "./screenplay";

/** Where a member can be: the tray, a shiver, or an open menu. */
export type Place = Question<Locator>;

export const theTray: Place = (actor) => actor.page.getByRole("complementary");

export const theShiver =
  (name: string): Place =>
  (actor) =>
    actor.page.getByRole("article", { name: `${name} shiver` });

export const theMenu: Place = (actor) => actor.page.getByRole("dialog");

export const thePage: Place = (actor) => actor.page.locator("body");

/** A member's chip, anywhere or in one place. */
export const theMember =
  (name: string, place: Place = thePage): Question<Locator> =>
  (actor) =>
    place(actor).getByRole("button", { name: new RegExp(`^${name},`) });

/** The choice to move the open menu's member to a shiver. */
export const theChoice =
  (shiver: string): Question<Locator> =>
  (actor) =>
    theMenu(actor).getByRole("button", { name: `Move to ${shiver}` });

export const theChoices: Question<Locator> = (actor) =>
  theMenu(actor).getByRole("button", { name: /^Move to/ });

/** The message at the bottom after a change ("Moved Kael to Tiger · Undo"). */
export const theMessage: Question<Locator> = (actor) => actor.page.locator(".toast-message");

export const theText =
  (text: string): Question<Locator> =>
  (actor) =>
    actor.page.getByText(text, { exact: true });

export const theButton =
  (name: string | RegExp, place: Place = thePage): Question<Locator> =>
  (actor) =>
    place(actor).getByRole("button", { name });

/** How far the page scrolls sideways; 0 when nothing sticks out. */
export const sidewaysScroll: Question<Promise<number>> = (actor) =>
  actor.page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );

/** Whether the open menu is fully on screen. */
export const theMenuFitsOnScreen: Question<Promise<boolean>> = async (actor) => {
  const box = await theMenu(actor).boundingBox();
  const view = actor.page.viewportSize();
  if (!box || !view) return false;
  return (
    box.x >= 0 &&
    box.y >= 0 &&
    box.x + box.width <= view.width + 1 &&
    box.y + box.height <= view.height + 1
  );
};
