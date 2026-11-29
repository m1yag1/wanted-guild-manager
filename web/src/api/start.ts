import type { Api } from "./api";
import { FakeApi } from "./fakeApi";
import { HttpApi } from "./httpApi";

/** /demo (or ?demo) runs on sample data; /builder on the real API. */
export function isDemo(location: Pick<Location, "pathname" | "search">): boolean {
  return location.pathname.startsWith("/demo") || new URLSearchParams(location.search).has("demo");
}

/**
 * The API the page uses. On /builder, a one-time token in the link (#t=...) is
 * swapped for a session cookie and then removed from the address bar, so it
 * isn't left in history or shared by accident.
 */
export async function startApi(
  location: Pick<Location, "pathname" | "search" | "hash">,
  history: Pick<History, "replaceState">,
  http: HttpApi = new HttpApi(),
): Promise<Api> {
  if (isDemo(location)) return new FakeApi();
  const token = new URLSearchParams(location.hash.slice(1)).get("t");
  if (token) {
    history.replaceState(null, "", location.pathname + location.search);
    // A used or expired link fails here; loading the board then explains.
    await http.signIn(token).catch(() => undefined);
  }
  return http;
}
