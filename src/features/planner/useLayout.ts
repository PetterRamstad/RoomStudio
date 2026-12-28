import { useCallback, useEffect, useReducer } from "react";
import type { Layout } from "./layout";

type State = { past: Layout[]; present: Layout; future: Layout[]; gesture: string | null };
type Action =
  | { type: "change"; next: (layout: Layout) => Layout; gesture?: string }
  | { type: "undo" }
  | { type: "redo" };

const HISTORY_LIMIT = 100;

function reducer(state: State, action: Action): State {
  if (action.type === "undo") {
    const previous = state.past[state.past.length - 1];
    if (!previous) return state;
    return { past: state.past.slice(0, -1), present: previous, future: [state.present, ...state.future], gesture: null };
  }
  if (action.type === "redo") {
    const [next, ...future] = state.future;
    if (!next) return state;
    return { past: [...state.past, state.present], present: next, future, gesture: null };
  }
  const present = action.next(state.present);
  if (present === state.present || JSON.stringify(present) === JSON.stringify(state.present)) return state;
  // One drag sends many changes. They share a gesture name, so they undo as a single step.
  if (action.gesture && action.gesture === state.gesture) return { ...state, present, future: [] };
  return {
    past: [...state.past, state.present].slice(-HISTORY_LIMIT),
    present, future: [], gesture: action.gesture ?? null,
  };
}

export type ChangeLayout = (next: (layout: Layout) => Layout, gesture?: string) => void;

/** The planner's layout with undo and redo. */
export function useLayout(initial: () => Layout) {
  const [state, dispatch] = useReducer(reducer, null, () => ({ past: [], present: initial(), future: [], gesture: null }));
  const change = useCallback<ChangeLayout>((next, gesture) => dispatch({ type: "change", next, gesture }), []);
  const undo = useCallback(() => dispatch({ type: "undo" }), []);
  const redo = useCallback(() => dispatch({ type: "redo" }), []);
  return { layout: state.present, change, undo, redo, canUndo: state.past.length > 0, canRedo: state.future.length > 0 };
}

/** Undo and redo shortcuts, left alone while the person is typing in a field. */
export function useUndoShortcuts(enabled: boolean, undo: () => void, redo: () => void) {
  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select, dialog")) return;
      const key = event.key.toLowerCase();
      if (key !== "z" && key !== "y") return;
      event.preventDefault();
      if (key === "y" || event.shiftKey) redo();
      else undo();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [enabled, undo, redo]);
}
