import { useCallback, useEffect, useRef, useState } from "react";
import { useApi } from "@/api/context";
import { ConflictError } from "@/api/api";
import type { Board } from "@/api/types";
export function useBoard(eventId: string) {
  const api = useApi();
  const [board, setBoard] = useState<Board | null>(null);
  const ref = useRef<Board | null>(null);
  const [status, setStatus] = useState("Saved");
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState("");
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
    } catch {
      setError("Unable to load the board. Please try again.");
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
  const publish = async () => {
    if (!(await save())) return null;
    if (dirty.current && !(await save())) return null;
    try {
      const result = await api.publish(eventId);
      await reload();
      return result;
    } catch {
      setError("Could not publish. Please try again.");
      return null;
    }
  };
  return { board, update, status, conflict, error, reload, publish, save };
}
