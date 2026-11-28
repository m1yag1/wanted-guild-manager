import { useEffect, useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  ArrowLeft,
  ArrowUpRight,
  CalendarDays,
  Clock3,
  Users,
  Plus,
  Trash2,
  Check,
  AlertTriangle,
  Send,
  X,
  Shield,
  Anchor,
  Pencil,
  LoaderCircle,
} from "lucide-react";
import type { Board, Member, Role, Static } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import {
  balance,
  deleteShiver,
  emptyRoles,
  moveMember,
  newShiver,
  renameShiver,
  roles,
  targets,
  warnings,
} from "@/board/logic";
import { useBoard } from "@/board/use-board";
import { MemberChip, MemberContent, roleIcons } from "./member-chip";

function Shark() {
  return (
    <svg className="shark" viewBox="0 0 48 48" fill="currentColor" aria-label="Shark">
      <path d="M4 27c8-5 13-7 20-8l4-12 5 13c5 1 8 3 11 5l-8 4-8-1-9 5-1-6-8 2-6 7V27Z" />
      <circle cx="36" cy="23" r="1.2" fill="var(--background)" />
    </svg>
  );
}
function Party({
  party,
  board,
  selected,
  select,
  place,
  remove,
  rename,
  shake,
}: {
  party: Static;
  board: Board;
  selected: string | null;
  select: (id: string) => void;
  place: (id: string | null) => void;
  remove: () => void;
  rename: (name: string) => void;
  shake: boolean;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: party.id });
  const counts = balance(board, party);
  const issues = warnings(board, party);
  return (
    <article
      ref={setNodeRef}
      className={`party-card ${isOver ? "drop-active" : ""} ${shake ? "shake" : ""}`}
      aria-label={`${party.name} shiver`}
      onClick={(e) => {
        if (selected && !(e.target as HTMLElement).closest("button,input")) place(party.id);
      }}
    >
      <div className="flex items-center gap-2">
        <Anchor size={17} className="text-primary" />
        <input
          aria-label={`Rename ${party.name}`}
          className="name-input"
          value={party.name}
          maxLength={40}
          onChange={(e) => rename(e.target.value)}
        />
        <Pencil size={12} className="shrink-0 text-muted-foreground" />
        <Button
          variant="ghost"
          size="icon"
          className="shrink-0 text-muted-foreground"
          title={`Delete ${party.name}`}
          aria-label={`Delete ${party.name}`}
          onClick={remove}
        >
          <Trash2 />
        </Button>
      </div>
      <div className="mb-4 mt-1 grid grid-cols-3 gap-1.5">
        {roles.map((role) => {
          const Icon = roleIcons[role];
          const filled = counts[role] === targets[role];
          return (
            <span key={role} className={`role-pill ${filled ? "filled" : ""}`}>
              <Icon size={12} />
              <span>
                {role} {counts[role]}/{targets[role]}
                {counts[role] < targets[role] ? " needed" : ""}
              </span>
            </span>
          );
        })}
      </div>
      <div className="flex flex-col gap-2">
        {party.memberIds.map((id) => {
          const member = board.members.find((m) => m.userId === id);
          return member ? (
            <MemberChip key={id} member={member} selected={selected === id} onSelect={select} />
          ) : null;
        })}
        {emptyRoles(board, party).map((role, i) => {
          const Icon = roleIcons[role];
          return (
            <Button
              key={`empty-${i}`}
              variant="ghost"
              className="empty-slot"
              aria-label={`Place in ${party.name}, ${role} slot ${i + 1}`}
              onClick={() => place(party.id)}
            >
              <Icon size={15} />
              <span>{role} needed</span>
              <Plus size={14} className="ml-auto" />
            </Button>
          );
        })}
      </div>
      <div className="mt-3 flex items-center justify-between gap-2">
        <span className="text-[11px] text-muted-foreground">
          {party.memberIds.length} of 6 members
        </span>
        <Button
          variant="ghost"
          className="h-11 px-2 text-xs text-primary"
          aria-label={`Place in ${party.name}`}
          onClick={() => place(party.id)}
        >
          {selected ? "Place member" : "Shiver"}
          <ArrowUpRight />
        </Button>
      </div>
      {issues.length > 0 ? (
        <div className="party-warning">
          <AlertTriangle size={13} className="shrink-0" />
          <span>{issues.join(" · ")}</span>
        </div>
      ) : (
        <div className="party-warning text-healer">
          <Check size={13} />
          <span>Ready for battle</span>
        </div>
      )}
    </article>
  );
}
function Tray({
  members,
  selected,
  select,
  unassign,
  filter,
  setFilter,
}: {
  members: Member[];
  selected: string | null;
  select: (id: string) => void;
  unassign: () => void;
  filter: Role | "All";
  setFilter: (value: Role | "All") => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: "tray" });
  return (
    <aside
      ref={setNodeRef}
      className={`tray ${isOver ? "drop-active" : ""}`}
      onClick={(e) => {
        if (selected && !(e.target as HTMLElement).closest("button")) unassign();
      }}
    >
      <div className="tray-head">
        <div className="flex items-center justify-between">
          <h2 className="section-title">Unassigned</h2>
          <span className="rounded bg-secondary px-2 py-1 text-xs text-muted-foreground">
            {members.length}
          </span>
        </div>
        <div className="mt-3 flex gap-1" aria-label="Filter by role">
          {(["All", ...roles] as const).map((role) => (
            <Button
              key={role}
              variant="ghost"
              className="filter-button text-muted-foreground"
              data-active={filter === role}
              aria-pressed={filter === role}
              onClick={() => setFilter(role)}
            >
              {role}
            </Button>
          ))}
        </div>
        {selected && (
          <Button variant="outline" className="mt-3 w-full" onClick={unassign}>
            Return selected member to tray
            <ArrowLeft />
          </Button>
        )}
      </div>
      <div className="tray-body">
        {roles
          .filter((role) => filter === "All" || role === filter)
          .map((role) => {
            const group = members.filter((m) => m.role === role);
            const Icon = roleIcons[role];
            return (
              <section key={role} className="mt-4">
                <div
                  className={`role-${role.toLowerCase()} mb-2 flex items-center gap-2 text-xs font-semibold`}
                >
                  <Icon size={14} className="role-icon" />
                  <span>{role}</span>
                  <span className="ml-auto text-muted-foreground">{group.length}</span>
                </div>
                <div className="flex flex-col gap-2">
                  {group.map((member) => (
                    <MemberChip
                      key={member.userId}
                      member={member}
                      selected={selected === member.userId}
                      onSelect={select}
                    />
                  ))}
                  {group.length === 0 && (
                    <p className="py-3 text-xs text-muted-foreground">
                      All {role.toLowerCase()} members assigned
                    </p>
                  )}
                </div>
              </section>
            );
          })}
      </div>
    </aside>
  );
}
export function ShiverBoard() {
  const { board, update, status, conflict, error, reload, publish, save } = useBoard("siege-01");
  const [selected, setSelected] = useState<string | null>(null);
  const [filter, setFilter] = useState<Role | "All">("All");
  const [active, setActive] = useState<string | null>(null);
  const [shake, setShake] = useState<string | null>(null);
  const [sheet, setSheet] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [notice, setNotice] = useState<{ text: string; url?: string } | null>(null);
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 8 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 300, tolerance: 8 } }),
    useSensor(KeyboardSensor),
  );
  const localTime = board
    ? new Date(board.event.startsAt).toLocaleString(undefined, {
        weekday: "short",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZoneName: "short",
      })
    : "";
  useEffect(() => {
    if (!notice || notice.url) return;
    const t = setTimeout(() => setNotice(null), 4000);
    return () => clearTimeout(t);
  }, [notice]);
  if (!board)
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <Shark />
        <p>{error || "Loading event roster..."}</p>
        {error && <Button onClick={() => void reload()}>Try again</Button>}
      </main>
    );
  const assigned = new Set(board.statics.flatMap((p) => p.memberIds));
  const unassigned = board.members.filter((m) => !assigned.has(m.userId));
  const issues = board.statics.flatMap((p) => warnings(board, p).map((w) => `${p.name}: ${w}`));
  const selectedMember = board.members.find((m) => m.userId === selected);
  const select = (id: string) => {
    const m = board.members.find((m) => m.userId === id);
    if (m?.withdrawn) {
      setNotice({ text: "This member is no longer signed up" });
      return;
    }
    setSelected(selected === id ? null : id);
  };
  const place = (target: string | null, id = selected) => {
    if (!id || conflict) return;
    const result = moveMember(board, id, target);
    if (result.error) {
      setNotice({ text: result.error });
      setShake(target);
      setTimeout(() => setShake(null), 350);
    } else {
      if (result.board !== board) update(result.board);
      setSelected(null);
    }
  };
  const activeMember = board.members.find((m) => m.userId === active);
  const doPublish = async () => {
    setPublishing(true);
    const result = await publish();
    setPublishing(false);
    if (result) {
      setSheet(false);
      setNotice({ text: "Shivers published · Demo Discord link", url: result.messageUrl });
    }
  };
  return (
    <DndContext
      sensors={sensors}
      onDragStart={(e) => {
        setActive(String(e.active.id));
        setSelected(null);
      }}
      onDragCancel={() => setActive(null)}
      onDragEnd={(e) => {
        if (e.over) place(e.over.id === "tray" ? null : String(e.over.id), String(e.active.id));
        setActive(null);
      }}
    >
      <header className="app-header">
        <div className="app-shell flex h-[76px] items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Shark />
            <span className="brand">
              Shiver Builder
              <span className="ml-3 hidden border-l border-border pl-3 font-sans text-xs font-normal text-muted-foreground sm:inline">
                THRONE AND LIBERTY
              </span>
            </span>
          </div>
          <span className="flex items-center gap-2 text-xs text-muted-foreground">
            <Shield size={15} />
            <span className="hidden sm:inline">Guild admin</span>
          </span>
        </div>
      </header>
      <main className="app-shell">
        <section className="py-8 sm:py-10">
          <div className="mb-3 flex items-center gap-2 text-[11px] font-medium uppercase text-primary">
            <span className="status-dot bg-primary" />
            Event roster<span className="mx-1 text-muted-foreground">/</span>
            <span className="text-muted-foreground">Guild warfare</span>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="event-heading">{board.event.title}</h1>
            <span
              className={`badge ${board.changedSincePublish ? "badge-changed" : board.publishedAt ? "badge-published" : ""}`}
            >
              {board.changedSincePublish ? (
                <AlertTriangle size={12} />
              ) : board.publishedAt ? (
                <Check size={12} />
              ) : (
                <Clock3 size={12} />
              )}
              {board.changedSincePublish
                ? "Changed since publish"
                : board.publishedAt
                  ? "Published"
                  : "Not published"}
            </span>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-2">
              <Shield size={14} />
              {board.event.type}
            </span>
            <span className="flex items-center gap-2">
              <CalendarDays size={14} />
              {localTime || "Scheduled event"}
            </span>
            <span className="flex items-center gap-2">
              <Users size={14} />
              {board.members.filter((m) => !m.withdrawn).length} signed up
            </span>
          </div>
        </section>
        {conflict && (
          <div
            role="alert"
            className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-md border border-warning bg-card p-4 text-warning"
          >
            <span>Another admin changed this board</span>
            <Button
              variant="outline"
              onClick={() => {
                setSelected(null);
                void reload();
              }}
            >
              Reload
            </Button>
          </div>
        )}
        {error && (
          <div role="alert" className="mb-5 flex items-center justify-between text-destructive">
            {error}
            <Button variant="outline" onClick={() => void save()}>
              Retry
            </Button>
          </div>
        )}
        <div className="board-layout">
          <Tray
            members={unassigned}
            selected={selected}
            select={select}
            unassign={() => place(null)}
            filter={filter}
            setFilter={setFilter}
          />
          <section>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-baseline gap-2">
                <h2 className="section-title">Shivers</h2>
                <span className="text-xs text-muted-foreground">(statics)</span>
                <span className="ml-1 rounded bg-secondary px-2 py-1 text-xs text-muted-foreground">
                  {board.statics.length}
                </span>
              </div>
              <Button
                variant="outline"
                onClick={() => update(newShiver(board, crypto.randomUUID()))}
                disabled={conflict}
              >
                <Plus />
                New shiver
              </Button>
            </div>
            <div className="mb-5 flex items-center gap-4 border-b border-border pb-4 text-xs text-muted-foreground">
              <span>
                <strong className="font-semibold text-foreground">{assigned.size}</strong> assigned
              </span>
              <span>
                <strong className="font-semibold text-foreground">
                  {unassigned.filter((m) => !m.withdrawn).length}
                </strong>{" "}
                available
              </span>
              <span className="ml-auto flex items-center gap-1.5 text-healer">
                <Check size={13} />
                {board.statics.filter((p) => warnings(board, p).length === 0).length} ready
              </span>
            </div>
            <div className="shiver-grid">
              {board.statics.map((party) => (
                <Party
                  key={party.id}
                  party={party}
                  board={board}
                  selected={selected}
                  select={select}
                  place={place}
                  remove={() => update(deleteShiver(board, party.id))}
                  rename={(name) => update(renameShiver(board, party.id, name))}
                  shake={shake === party.id}
                />
              ))}
              <Button
                variant="ghost"
                className="add-party"
                onClick={() => update(newShiver(board, crypto.randomUUID()))}
                disabled={conflict}
              >
                <span className="flex size-10 items-center justify-center rounded-full border border-border">
                  <Plus size={20} />
                </span>
                <span>New shiver</span>
              </Button>
            </div>
          </section>
        </div>
      </main>
      <footer className="bottom-bar">
        <div className="app-shell flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2 text-xs text-muted-foreground">
            {status === "Saved" ? (
              <Check size={15} className="text-healer" />
            ) : status === "Saving..." ? (
              <LoaderCircle size={15} className="animate-spin" />
            ) : (
              <AlertTriangle size={15} className="text-warning" />
            )}
            <span>
              {selectedMember ? (
                <>
                  <strong className="text-primary">{selectedMember.name}</strong> selected
                </>
              ) : (
                status
              )}
            </span>
            {selectedMember && (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Clear selection"
                onClick={() => setSelected(null)}
              >
                <X />
              </Button>
            )}
            <span className="ml-2 hidden border-l border-border pl-4 sm:inline">
              {board.statics.length} shivers · {assigned.size} members assigned
            </span>
          </div>
          <Button
            onClick={() => setSheet(true)}
            disabled={conflict || board.statics.length === 0}
            className="px-5 font-semibold"
          >
            <Send />
            Publish<span className="hidden sm:inline">to Discord</span>
          </Button>
        </div>
      </footer>
      <Dialog open={sheet} onOpenChange={setSheet}>
        <DialogContent className="publish-sheet">
          <div className="mb-2 flex size-11 items-center justify-center rounded-md bg-secondary text-primary">
            <Send size={21} />
          </div>
          <DialogTitle>Publish Shivers</DialogTitle>
          <DialogDescription>
            {board.statics.length} shivers with {assigned.size} members for {board.event.title}.
            This demo saves in memory and returns an example Discord link.
          </DialogDescription>
          {issues.length ? (
            <div className="rounded-md border border-border bg-surface p-4">
              <h3 className="mb-3 flex items-center gap-2 font-semibold text-warning">
                <AlertTriangle size={16} />
                {issues.length} warnings
              </h3>
              <ul className="space-y-2 text-sm text-muted-foreground">
                {issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="flex items-center gap-2 text-healer">
              <Check size={16} />
              All shivers are ready for battle.
            </p>
          )}
          <div className="mt-2 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setSheet(false)} disabled={publishing}>
              Cancel
            </Button>
            <Button onClick={() => void doPublish()} disabled={publishing}>
              <Send />
              {publishing ? "Publishing..." : "Confirm publish"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
      {notice && (
        <div className="toast-message" role="status">
          <div className="flex items-center gap-3">
            <span>{notice.text}</span>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Dismiss notification"
              onClick={() => setNotice(null)}
            >
              <X />
            </Button>
          </div>
          {notice.url && (
            <a
              className="inline-flex min-h-11 items-center gap-2 font-semibold text-primary"
              href={notice.url}
              target="_blank"
              rel="noreferrer"
            >
              View Discord message
              <ArrowUpRight size={15} />
            </a>
          )}
        </div>
      )}
      <DragOverlay>
        {activeMember && (
          <div
            className={`member-chip role-${activeMember.role.toLowerCase()} flex max-w-[320px] shadow-lg`}
          >
            <MemberContent member={activeMember} />
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}
