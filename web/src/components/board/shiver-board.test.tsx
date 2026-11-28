import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { FakeApi } from "@/api/fakeApi";
import { ApiProvider } from "@/api/context";
import { ShiverBoard } from "./shiver-board";
afterEach(cleanup);
async function start(api = new FakeApi()) {
  render(
    <ApiProvider api={api}>
      <ShiverBoard />
    </ApiProvider>,
  );
  await screen.findByRole("heading", { name: "Castle Siege" });
  return api;
}
const member = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name},`) });
describe("Shiver board interactions", () => {
  it("tap selects a member, assigns them, and autosaves after one second", async () => {
    const api = await start();
    fireEvent.click(member("Brutus"));
    expect(member("Brutus")).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Place in Mako" }));
    expect(
      within(screen.getByRole("article", { name: "Mako shiver" })).getByRole("button", {
        name: /^Brutus,/,
      }),
    ).toBeInTheDocument();
    await waitFor(
      async () =>
        expect(
          (await api.getBoard("siege-01")).statics.find((s) => s.id === "s2")?.memberIds,
        ).toContain("m3"),
      { timeout: 2500 },
    );
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });
  it("moves between shivers then returns a member to the tray", async () => {
    await start();
    fireEvent.click(member("Aegis"));
    fireEvent.click(screen.getByRole("button", { name: "Place in Tiger" }));
    expect(
      within(screen.getByRole("article", { name: "Tiger shiver" })).getByRole("button", {
        name: /^Aegis,/,
      }),
    ).toBeInTheDocument();
    fireEvent.click(member("Aegis"));
    fireEvent.click(screen.getByRole("button", { name: /Return selected member/ }));
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Aegis,/ }),
    ).toBeInTheDocument();
  });
  it("refuses a full shiver and does not move the member", async () => {
    await start();
    fireEvent.click(member("Brutus"));
    fireEvent.click(screen.getByRole("button", { name: "Place in Hammerhead" }));
    expect(screen.getByText("This shiver is full (6/6)")).toBeInTheDocument();
    expect(
      within(screen.getByRole("complementary")).getByRole("button", { name: /^Brutus,/ }),
    ).toBeInTheDocument();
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
    fireEvent.click(screen.getByRole("button", { name: "Place in Mako" }));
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
});
