import { test as base, type APIRequestContext, type Page } from "@playwright/test";

/**
 * The actor (screenplay) pattern: an actor with abilities performs tasks and
 * answers questions, so tests read as what a person does, not how the page is
 * built. Tasks live in tasks.ts and questions in questions.ts.
 */

/** Something an actor can use, here a browser page. */
export class BrowseTheWeb {
  constructor(readonly page: Page) {}
}

/** Something an actor can use: plain HTTP calls to the server. */
export class CallAnApi {
  constructor(readonly request: APIRequestContext) {}
}

/** Something an actor does, made of clicks, taps and typing. */
export type Task = (actor: Actor) => Promise<void>;

/** Something an actor looks at: a locator to assert on, or a value. */
export type Question<T> = (actor: Actor) => T;

export class Actor {
  constructor(
    readonly name: string,
    private readonly browser: BrowseTheWeb,
    private readonly http: CallAnApi,
  ) {}

  get page(): Page {
    return this.browser.page;
  }

  get request(): APIRequestContext {
    return this.http.request;
  }

  async attemptsTo(...tasks: Task[]): Promise<void> {
    for (const task of tasks) await task(this);
  }

  sees<T>(question: Question<T>): T {
    return question(this);
  }
}

/** Playwright's `test`, with an `admin` actor who has a browser and can call the API. */
export const test = base.extend<{ admin: Actor }>({
  admin: async ({ page, request }, use) => {
    await use(new Actor("Admin", new BrowseTheWeb(page), new CallAnApi(request)));
  },
});
export { expect } from "@playwright/test";
