import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@/api/api";
import { FakeApi } from "@/api/fakeApi";
import { ApiProvider } from "@/api/context";
import { ShiverBoard } from "./shiver-board";
afterEach(cleanup);
async function start(api = new FakeApi(), checkEveryMs = 60_000) {
  render(
    <ApiProvider api={api}>
      <ShiverBoard checkEveryMs={checkEveryMs} />
    </ApiProvider>,
  );
  await screen.findByRole("heading", { name: "Castle Siege" });
  return api;
}
const shiver = (name: string) => screen.getByRole("article", { name: `${name} shiver` });
const member = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name},`) });
describe("Shiver board interactions", () => {
  it("tap a member, pick a shiver, and it autosaves after one second", async () => {
    const api = await start();
    fireEvent.click(member("Brutus"));
    const sheet = await screen.findByRole("dialog");
    expect(sheet).toHaveTextContent("Unassigned");
    expect(within(sheet).getByRole("button", { name: "Move to Hammerhead" })).toBeDisabled();
    fireEvent.click(within(sheet).getByRole("button", { name: "Move to Mako" }));
    expect(within(shiver("Mako")).getByRole("button", { name: /^Brutus,/ })).toBeInTheDocument();
    expect(screen.getByText("Moved Brutus to Mako")).toBeInTheDocument();
    await waitFor(
      async () =>
        expect(
          (await api.getBoard("siege-01")).statics.find((s) => s.id === "s2")?.memberIds,
        ).toContain("m3"),
      { timeout: 2500 },
    );
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });
  it("moves a placed member to another shiver, then back to the tray", async () => {
    await start();
    fireEvent.click(member("Aegis"));
    const sheet = await screen.findByRole("dialog");
    expect(sheet).toHaveTextContent("In Hammerhead");
    expect(within(sheet).queryByRole("button", { name: "Move to Hammerhead" })).toBeNull();
    expect(within(sheet).getByRole("button", { name: "Move to Tiger" })).toHaveTextContent(
      "Needs Tank",
    );
    fireEvent.click(within(sheet).getByRole("button", { name: "Move to Tiger" }));
    expect(within(shiver("Tiger")).getByRole("button", { name: /^Aegis,/ })).toBeInTheDocument();
    fireEvent.click(member("Aegis"));
    fireEvent.click(await screen.findByRole("button", { name: "Back to tray" }));
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Aegis,/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("Aegis back to tray")).toBeInTheDocument();
  });
  it("undoes the last move", async () => {
    await start();
    fireEvent.click(member("Brutus"));
    fireEvent.click(await screen.findByRole("button", { name: "Move to Mako" }));
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Brutus,/ }),
    ).toBeInTheDocument();
  });
  it("fills an empty slot from a list of that role", async () => {
    await start();
    fireEvent.click(
      within(shiver("Tiger")).getByRole("button", { name: "Pick a Healer for Tiger" }),
    );
    const sheet = await screen.findByRole("dialog");
    expect(sheet).toHaveTextContent("Pick a Healer for 3. Tiger");
    expect(sheet).toHaveTextContent("2 unassigned Healer");
    fireEvent.click(within(sheet).getByRole("button", { name: /^Elowen,/ }));
    expect(within(shiver("Tiger")).getByRole("button", { name: /^Elowen,/ })).toBeInTheDocument();
  });
  it("shows each shiver's number before its name", async () => {
    await start();
    expect(shiver("Mako")).toHaveTextContent(/^2\./);
    fireEvent.click(member("Brutus"));
    expect(await screen.findByRole("button", { name: "Move to Tiger" })).toHaveTextContent(
      "3. Tiger",
    );
  });
  it("locks a shiver so its members stay put, and unlocks it", async () => {
    await start();
    fireEvent.click(within(shiver("Mako")).getByRole("button", { name: "Lock Mako" }));
    expect(within(shiver("Mako")).queryByRole("button", { name: /^Ironclad,/ })).toBeNull();
    expect(within(shiver("Mako")).getByRole("list")).toHaveTextContent("IroncladPaladin");
    fireEvent.click(member("Brutus"));
    expect(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Move to Mako" }),
    ).toBeDisabled();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    fireEvent.click(within(shiver("Mako")).getByRole("button", { name: "Unlock Mako" }));
    expect(within(shiver("Mako")).getByRole("button", { name: /^Ironclad,/ })).toBeInTheDocument();
  });
  it("refuses a full shiver and does not move the member", async () => {
    await start();
    fireEvent.click(within(shiver("Tiger")).getByRole("button", { name: /^Sable,/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Move to Mako" }));
    fireEvent.click(within(shiver("Tiger")).getByRole("button", { name: /^Draven,/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Move to Mako" }));
    expect(within(shiver("Mako")).getAllByRole("button", { name: /DPS$/ })).toHaveLength(4);
    fireEvent.click(member("Brutus"));
    expect(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Move to Mako" }),
    ).toBeDisabled();
  });
  it("shows composition warnings without blocking party placement", async () => {
    await start();
    expect(
      within(screen.getByRole("article", { name: "Tiger shiver" })).getByText(
        "No tank · No healer · 4 open slots",
      ),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("article", { name: "Hammerhead shiver" })).getByText(
        "Ready for battle",
      ),
    ).toBeInTheDocument();
  });
  it("confirms warnings, publishes, and exposes a Discord success link", async () => {
    const api = await start();
    fireEvent.click(screen.getByRole("button", { name: /^Publish/ }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("Tiger: No tank");
    fireEvent.click(screen.getByRole("button", { name: "Confirm publish" }));
    expect(await screen.findByRole("link", { name: "View Discord message" })).toHaveAttribute(
      "href",
      "https://discord.com/channels/@me",
    );
    expect(screen.getByText("Published", { exact: true })).toBeInTheDocument();
    expect((await api.getBoard("siege-01")).publishedAt).not.toBeNull();
  });
  it("shows conflict after a stale save and reloads the other admin’s board", async () => {
    const api = await start();
    const b = await api.getBoard("siege-01");
    await api.saveBoard("siege-01", { ...b, event: { ...b.event, title: "Updated Siege" } });
    fireEvent.click(member("Brutus"));
    fireEvent.click(await screen.findByRole("button", { name: "Move to Mako" }));
    expect(await screen.findByRole("alert", {}, { timeout: 2500 })).toHaveTextContent(
      "Another admin changed this board",
    );
    fireEvent.click(screen.getByRole("button", { name: "Reload" }));
    expect(await screen.findByRole("heading", { name: "Updated Siege" })).toBeInTheDocument();
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Brutus,/ }),
    ).toBeInTheDocument();
  });
  it("deleting a shiver returns its members and filtering preserves role groups", async () => {
    await start();
    fireEvent.click(screen.getByRole("button", { name: "Delete Hammerhead" }));
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Aegis,/ }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Healer" }));
    expect(
      within(screen.getByRole("complementary")).queryByRole("button", { name: /^Aegis,/ }),
    ).not.toBeInTheDocument();
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Lunara,/ }),
    ).toBeInTheDocument();
  });
  it("shows another admin's changes when nothing here is unsaved", async () => {
    const api = await start(new FakeApi(), 50);
    const b = await api.getBoard("x");
    await api.saveBoard("x", {
      ...b,
      statics: b.statics.map((s) =>
        s.id === "s2" ? { ...s, memberIds: [...s.memberIds, "m3"] } : s,
      ),
    });

    expect(await screen.findByText("Updated by another admin")).toBeInTheDocument();
    expect(within(shiver("Mako")).getByRole("button", { name: /^Brutus,/ })).toBeInTheDocument();
  });

  it("warns before saving over another admin's changes", async () => {
    const api = await start(new FakeApi(), 50);
    fireEvent.click(screen.getByRole("button", { name: "Delete Tiger" })); // unsaved for a second
    const b = await api.getBoard("x");
    await api.saveBoard("x", { ...b, event: { ...b.event, title: "Other" } });

    expect(await screen.findByRole("alert")).toHaveTextContent("Another admin changed this board");
  });

  it("notes when sign-ups are still open", async () => {
    const api = new FakeApi();
    const b = await api.getBoard("x");
    await start(new FakeApi({ ...b, event: { ...b.event, signups: "open" } }));

    expect(
      screen.getByText("Sign-ups are still open, so the list may change."),
    ).toBeInTheDocument();
  });

  it("notes when the event isn't posted yet", async () => {
    const api = new FakeApi();
    const b = await api.getBoard("x");
    await start(new FakeApi({ ...b, event: { ...b.event, signups: "waiting" } }));

    expect(screen.getByText("Not posted yet, so nobody can sign up.")).toBeInTheDocument();
  });

  it("shows the server's reason when the board can't load", async () => {
    class ExpiredLink extends FakeApi {
      override async getBoard(): Promise<never> {
        throw new ApiError(401, "This link has expired. Get a new one with /wgm static build.");
      }
    }
    const api = new ExpiredLink();
    render(
      <ApiProvider api={api}>
        <ShiverBoard />
      </ApiProvider>,
    );

    expect(await screen.findByText(/This link has expired/)).toBeInTheDocument();
  });
});
