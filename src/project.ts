import { parseLayout, SAMPLE_LAYOUT, type Layout } from "./features/planner/layout";

/** Everything the browser remembers. Photos, results and the API token are never stored. */
export type Project = { layout: Layout; roomType: string; style: string; brief: string };

export const ROOM_TYPES = ["Living room", "Bedroom", "Dining room", "Home office", "Kitchen", "Children's room"];
export const STYLES = ["Scandinavian", "Japandi", "Modern", "Industrial", "Mid-century", "Minimalist", "Warm contemporary"];

export const SAMPLE_PROJECT: Project = {
  layout: SAMPLE_LAYOUT,
  roomType: "Living room",
  style: "Scandinavian",
  brief: "A calm living room with natural oak, linen textures, warm lighting and uncluttered surfaces.",
};

const STORAGE_KEY = "roomstudio.project.v1";
const pick = (value: unknown, allowed: string[], fallback: string) =>
  typeof value === "string" && allowed.includes(value) ? value : fallback;

/** Reads the exported file format, which is also what autosave uses. Throws a readable error if it is not one. */
export function parseProject(value: unknown): Project {
  const layout = parseLayout(value);
  const source = value as { room: { type?: unknown; style?: unknown }; prompt?: unknown };
  return {
    layout,
    roomType: pick(source.room.type, ROOM_TYPES, SAMPLE_PROJECT.roomType),
    style: pick(source.room.style, STYLES, SAMPLE_PROJECT.style),
    brief: typeof source.prompt === "string" ? source.prompt.slice(0, 4000) : SAMPLE_PROJECT.brief,
  };
}

export function serializeProject({ layout, roomType, style, brief }: Project) {
  return { version: 1, room: { ...layout.room, height: 2.6, type: roomType, style }, items: layout.items, prompt: brief };
}

export function loadProject(): Project {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored ? parseProject(JSON.parse(stored)) : SAMPLE_PROJECT;
  } catch {
    return SAMPLE_PROJECT;
  }
}

/** Returns false when the browser refuses storage, for example in private mode or when it is full. */
export function saveProject(project: Project): boolean {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(serializeProject(project)));
    return true;
  } catch {
    return false;
  }
}
