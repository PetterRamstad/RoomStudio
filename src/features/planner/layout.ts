/** Pure layout rules for the planner. No React, no DOM, so they can be tested directly. */

export type Kind =
  | "sofa" | "armchair" | "chair" | "table" | "desk" | "bed"
  | "wardrobe" | "shelf" | "rug" | "plant" | "lamp" | "other";

/** Quarter turns clockwise on the floor plan. 0 means the front faces away from the back wall. */
export type Facing = 0 | 1 | 2 | 3;

/** x and z are metres from the left and back walls. w and d are the footprint as placed, after rotation. */
export type Item = {
  id: string; name: string; kind?: Kind;
  x: number; z: number; w: number; d: number;
  color: string; facing?: Facing;
};

export type Room = { width: number; depth: number };
export type Layout = { room: Room; items: Item[] };
export type Preset = { kind: Kind; name: string; w: number; d: number; color: string };

export const ROOM_MIN = 1;
export const ROOM_MAX = 15;
export const ITEM_MIN = 0.1;
export const MAX_ITEMS = 100;
const SNAP = 0.05;
const WALL_SNAP = 0.1;

export const PRESETS: Preset[] = [
  { kind: "sofa", name: "Sofa", w: 2.2, d: 0.9, color: "#7f9a8a" },
  { kind: "armchair", name: "Armchair", w: 0.8, d: 0.8, color: "#c98a5e" },
  { kind: "table", name: "Table", w: 1.4, d: 0.8, color: "#b08a5f" },
  { kind: "chair", name: "Chair", w: 0.5, d: 0.5, color: "#b08a5f" },
  { kind: "bed", name: "Bed", w: 1.6, d: 2.05, color: "#7c93ad" },
  { kind: "wardrobe", name: "Wardrobe", w: 1.2, d: 0.6, color: "#d8d2c4" },
  { kind: "desk", name: "Desk", w: 1.4, d: 0.7, color: "#b08a5f" },
  { kind: "shelf", name: "Bookshelf", w: 0.9, d: 0.35, color: "#8a6a4c" },
  { kind: "rug", name: "Rug", w: 2.4, d: 1.7, color: "#d6cdb8" },
  { kind: "plant", name: "Plant", w: 0.45, d: 0.45, color: "#5f8058" },
  { kind: "lamp", name: "Floor lamp", w: 0.35, d: 0.35, color: "#e3c26b" },
];

export const COLORS = [
  { name: "Sage", value: "#7f9a8a" },
  { name: "Clay", value: "#c98a5e" },
  { name: "Oak", value: "#b08a5f" },
  { name: "Linen", value: "#d6cdb8" },
  { name: "Fjord blue", value: "#7c93ad" },
  { name: "Charcoal", value: "#4a5052" },
];

export const SAMPLE_LAYOUT: Layout = {
  room: { width: 5, depth: 4 },
  items: [
    { id: "rug", name: "Rug", kind: "rug", x: 1.15, z: 0.75, w: 2.7, d: 1.9, color: "#d6cdb8", facing: 0 },
    { id: "sofa", name: "Sofa", kind: "sofa", x: 1.4, z: 0.1, w: 2.2, d: 0.9, color: "#7f9a8a", facing: 0 },
    { id: "table", name: "Coffee table", kind: "table", x: 1.95, z: 1.5, w: 1.1, d: 0.6, color: "#b08a5f", facing: 0 },
    { id: "chair", name: "Accent chair", kind: "armchair", x: 4.05, z: 1.4, w: 0.8, d: 0.8, color: "#c98a5e", facing: 1 },
    { id: "plant", name: "Plant", kind: "plant", x: 4.4, z: 0.15, w: 0.45, d: 0.45, color: "#5f8058", facing: 0 },
  ],
};

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), Math.max(min, max));
/** Millimetre precision keeps saved files and form fields free of floating point noise. */
const tidy = (value: number) => Math.round(value * 1000) / 1000;

export function kindOf(item: Pick<Item, "name" | "kind">): Kind {
  if (item.kind) return item.kind;
  const name = item.name.toLowerCase();
  if (/sofa|couch/.test(name)) return "sofa";
  if (/armchair|accent chair/.test(name)) return "armchair";
  if (/chair|stool/.test(name)) return "chair";
  if (/desk/.test(name)) return "desk";
  if (/table/.test(name)) return "table";
  if (/bed/.test(name)) return "bed";
  if (/wardrobe|storage|cabinet|dresser/.test(name)) return "wardrobe";
  if (/shelf|bookcase/.test(name)) return "shelf";
  if (/rug|carpet/.test(name)) return "rug";
  if (/plant/.test(name)) return "plant";
  if (/lamp/.test(name)) return "lamp";
  return "other";
}

/** Keeps an item's size and position inside the room. */
export function fitItem(item: Item, room: Room): Item {
  const w = tidy(clamp(item.w, ITEM_MIN, room.width));
  const d = tidy(clamp(item.d, ITEM_MIN, room.depth));
  return { ...item, w, d, x: tidy(clamp(item.x, 0, room.width - w)), z: tidy(clamp(item.z, 0, room.depth - d)) };
}

export function resizeRoom(layout: Layout, patch: Partial<Room>): Layout {
  const room = {
    width: tidy(clamp(patch.width ?? layout.room.width, ROOM_MIN, ROOM_MAX)),
    depth: tidy(clamp(patch.depth ?? layout.room.depth, ROOM_MIN, ROOM_MAX)),
  };
  return { room, items: layout.items.map((item) => fitItem(item, room)) };
}

export function updateItem(layout: Layout, id: string, patch: Partial<Item>): Layout {
  return { ...layout, items: layout.items.map((item) => (item.id === id ? fitItem({ ...item, ...patch }, layout.room) : item)) };
}

/** Rounds a dragged position to 5 cm and pulls it flush when it is close to a wall. */
export function snapPosition(item: Item, room: Room, x: number, z: number): { x: number; z: number } {
  const axis = (value: number, max: number) => {
    if (value < WALL_SNAP) return 0;
    if (value > max - WALL_SNAP) return tidy(Math.max(0, max));
    return tidy(Math.round(value / SNAP) * SNAP);
  };
  return { x: axis(x, room.width - item.w), z: axis(z, room.depth - item.d) };
}

/** Turns an item a quarter clockwise around its own centre. */
export function rotateItem(layout: Layout, id: string): Layout {
  const item = layout.items.find((candidate) => candidate.id === id);
  if (!item) return layout;
  return updateItem(layout, id, {
    w: item.d, d: item.w,
    x: item.x + (item.w - item.d) / 2,
    z: item.z + (item.d - item.w) / 2,
    facing: (((item.facing ?? 0) + 1) % 4) as Facing,
  });
}

/** Finds the first free spot, scanning from the back wall, so new furniture does not land on top of old. */
function freeSpot(item: Item, layout: Layout): Item {
  const { room, items } = layout;
  for (let z = 0; z <= room.depth - item.d + 0.001; z += 0.1) {
    for (let x = 0; x <= room.width - item.w + 0.001; x += 0.1) {
      const candidate = { ...item, x: tidy(x), z: tidy(z) };
      if (!items.some((other) => collides(candidate, other))) return candidate;
    }
  }
  return { ...item, x: (room.width - item.w) / 2, z: (room.depth - item.d) / 2 };
}

export function addItem(layout: Layout, preset: Preset, id: string): Layout {
  const same = layout.items.filter((item) => item.name === preset.name || item.name.startsWith(preset.name + " ")).length;
  const item: Item = { ...preset, id, name: same ? `${preset.name} ${same + 1}` : preset.name, x: 0, z: 0, facing: 0 };
  return { ...layout, items: [...layout.items, fitItem(freeSpot(fitItem(item, layout.room), layout), layout.room)] };
}

export function duplicateItem(layout: Layout, id: string, newId: string): Layout {
  const source = layout.items.find((item) => item.id === id);
  if (!source) return layout;
  const copy = freeSpot({ ...source, id: newId, name: `${source.name} copy`.slice(0, 60) }, layout);
  return { ...layout, items: [...layout.items, fitItem(copy, layout.room)] };
}

export function removeItem(layout: Layout, id: string): Layout {
  return { ...layout, items: layout.items.filter((item) => item.id !== id) };
}

/** Rugs lie under other furniture, so they never count as a collision. */
function collides(a: Item, b: Item): boolean {
  if (kindOf(a) === "rug" || kindOf(b) === "rug") return false;
  const gap = 0.01;
  return a.x + a.w > b.x + gap && b.x + b.w > a.x + gap && a.z + a.d > b.z + gap && b.z + b.d > a.z + gap;
}

/** Maps each overlapping item's id to the names of what it overlaps. */
export function findOverlaps(items: Item[]): Map<string, string[]> {
  const result = new Map<string, string[]>();
  items.forEach((a) => {
    const names = items.filter((b) => b.id !== a.id && collides(a, b)).map((b) => b.name);
    if (names.length) result.set(a.id, names);
  });
  return result;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  Boolean(value) && typeof value === "object" && !Array.isArray(value);
const isNumber = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

/** Reads a saved or exported layout. Accepts files exported before rotation and furniture kinds existed. */
export function parseLayout(value: unknown): Layout {
  if (!isRecord(value) || !isRecord(value.room) || !Array.isArray(value.items)) {
    throw new Error("This is not a RoomStudio layout file. Choose a .json file exported from RoomStudio.");
  }
  const { width, depth } = value.room;
  if (!isNumber(width) || !isNumber(depth)) throw new Error("The layout file has no valid room width and depth.");
  if (value.items.length > MAX_ITEMS) throw new Error(`The layout file has more than ${MAX_ITEMS} items.`);
  const room = { width: tidy(clamp(width, ROOM_MIN, ROOM_MAX)), depth: tidy(clamp(depth, ROOM_MIN, ROOM_MAX)) };
  const kinds = new Set<string>([...PRESETS.map((preset) => preset.kind), "other"]);
  const ids = new Set<string>();
  const items = value.items.map((raw, index) => {
    if (!isRecord(raw) || ![raw.x, raw.z, raw.w, raw.d].every(isNumber)) {
      throw new Error(`Item ${index + 1} in the layout file is missing its size or position.`);
    }
    let id = typeof raw.id === "string" && raw.id ? raw.id : `item-${index}`;
    if (ids.has(id)) id = `${id}-${index}`;
    ids.add(id);
    const item: Item = {
      id,
      name: typeof raw.name === "string" && raw.name.trim() ? raw.name.trim().slice(0, 60) : "Furniture",
      x: raw.x as number, z: raw.z as number, w: raw.w as number, d: raw.d as number,
      color: typeof raw.color === "string" && /^#[0-9a-f]{6}$/i.test(raw.color) ? raw.color : "#b08a5f",
      facing: ([0, 1, 2, 3].includes(raw.facing as number) ? raw.facing : 0) as Facing,
    };
    item.kind = typeof raw.kind === "string" && kinds.has(raw.kind) ? (raw.kind as Kind) : kindOf(item);
    return fitItem(item, room);
  });
  return { room, items };
}
