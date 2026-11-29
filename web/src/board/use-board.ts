import { useCallback, useEffect, useRef, useState } from "react";
import { useApi } from "@/api/context";
import { ApiError, ConflictError } from "@/api/api";
import type { Board } from "@/api/types";
/** How often the page checks whether another admin changed the board. */
export const CHECK_EVERY_MS = 15_000;
const LOAD_FAILED = "Unable to load the board. Please try again.";

export function useBoard(eventId: string, checkEveryMs = CHECK_EVERY_MS) {
  const api = useApi();
  const [board, setBoard] = useState<Board | null>(null);
  const ref = useRef<Board | null>(null);
  const [status, setStatus] = useState("Saved");
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState("");
  const [updatedElsewhere, setUpdatedElsewhere] = useState(false);
  const dirty = useRef(false);
  const revision = useRef(0);
  const pending = useRef<Promise<boolean> | null>(null);
  const blocked = useRef(false);
  const reload = useCallback(async () => {
    try {
      if (pending.current) await pending.current;
      const next = await api.getBoard(eventId);
      ref.current = next;
      dirty.current = false;
      blocked.current = false;
      setBoard(next);
      setConflict(false);
      setError("");
      setStatus("Saved");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : LOAD_FAILED);
    }
  }, [api, eventId]);
  useEffect(() => {
    void reload();
  }, [reload]);
  const update = useCallback((next: Board) => {
    ref.current = next;
    dirty.current = true;
    revision.current++;
    setBoard(next);
    setStatus("Saving...");
  }, []);
  const save = useCallback(async (): Promise<boolean> => {
    if (pending.current) {
      const ok = await pending.current;
      if (!ok) return false;
    }
    if (blocked.current) return false;
    const snapshot = ref.current;
    if (!snapshot || !dirty.current) return true;
    const rev = revision.current;
    const task = (async () => {
      try {
        setStatus("Saving...");
        const saved = await api.saveBoard(eventId, snapshot);
        const next =
          revision.current === rev ? saved : { ...(ref.current as Board), version: saved.version };
        dirty.current = revision.current !== rev;
        ref.current = next;
        setBoard(next);
        setStatus(dirty.current ? "Saving..." : "Saved");
        setError("");
        return true;
      } catch (e) {
        if (e instanceof ConflictError) {
          blocked.current = true;
          setConflict(true);
          setStatus("Not saved");
        } else {
          setError("Could not save. Try again.");
          setStatus("Not saved");
        }
        return false;
      }
    })();
    pending.current = task;
    const ok = await task;
    pending.current = null;
    return ok;
  }, [api, eventId]);
  useEffect(() => {
    if (!board || !dirty.current || conflict) return;
    const timer = setTimeout(() => {
      void save();
    }, 1000);
    return () => clearTimeout(timer);
  }, [board, conflict, save]);
  // Every few seconds, look for another admin's changes. With nothing unsaved
  // here, show theirs; with unsaved changes, say so before a save is refused.
  useEffect(() => {
    const timer = setInterval(async () => {
      if (!ref.current || pending.current || blocked.current) return;
      try {
        const latest = await api.getBoard(eventId);
        if (!ref.current || latest.version === ref.current.version) return;
        if (dirty.current) {
          blocked.current = true;
          setConflict(true);
          setStatus("Not saved");
          return;
        }
        ref.current = latest;
        setBoard(latest);
        setUpdatedElsewhere(true);
      } catch {
        // Offline for a moment: the next check or save will tell.
      }
    }, checkEveryMs);
    return () => clearInterval(timer);
  }, [api, eventId, checkEveryMs]);
  const publish = async () => {
    if (!(await save())) return null;
    if (dirty.current && !(await save())) return null;
    try {
      const result = await api.publish(eventId);
      await reload();
      return result;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not publish. Please try again.");
      return null;
    }
  };
  const seenUpdate = useCallback(() => setUpdatedElsewhere(false), []);
  return {
    board,
    update,
    status,
    conflict,
    error,
    reload,
    publish,
    save,
    updatedElsewhere,
    seenUpdate,
  };
}
