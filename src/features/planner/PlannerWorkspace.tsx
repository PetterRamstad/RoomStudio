import { lazy, Suspense, useMemo, useState } from "react";
import { Box, Copy, Maximize, RotateCw, Trash2, TriangleAlert, Map as MapIcon } from "lucide-react";
import NumberField from "../../components/NumberField";
import { ROOM_TYPES } from "../../project";
import FloorPlan from "./FloorPlan";
import FurnitureSymbol from "./FurnitureSymbol";
import {
  addItem, COLORS, duplicateItem, findOverlaps, ITEM_MIN, MAX_ITEMS, PRESETS, removeItem, resizeRoom,
  ROOM_MAX, ROOM_MIN, rotateItem, updateItem, type Layout,
} from "./layout";
import type { ChangeLayout } from "./useLayout";

const ThreeRoom = lazy(() => import("./ThreeRoom"));

type Props = { layout: Layout; change: ChangeLayout; roomType: string; onRoomType: (value: string) => void };

const newId = (kind: string) => `${kind}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;

export default function PlannerWorkspace({ layout, change, roomType, onRoomType }: Props) {
  const { room, items } = layout;
  const [view, setView] = useState<"3d" | "plan">("3d");
  const [selected, setSelected] = useState(() => items.find((candidate) => candidate.id === "sofa")?.id ?? "");
  const [viewReset, setViewReset] = useState(0);
  const overlaps = useMemo(() => findOverlaps(items), [items]);
  const item = items.find((candidate) => candidate.id === selected);
  const clash = item && overlaps.get(item.id);

  const move = (id: string, position: { x: number; z: number }, gesture: string) =>
    change((current) => updateItem(current, id, position), gesture);
  const rotate = (id: string) => change((current) => rotateItem(current, id));
  const remove = (id: string) => {
    change((current) => removeItem(current, id));
    setSelected("");
  };
  const patch = (values: Parameters<typeof updateItem>[2], gesture?: string) =>
    item && change((current) => updateItem(current, item.id, values), gesture);

  return <div className="planner">
    <section className="stage planner-stage" aria-label="Room">
      <div className="stage-bar">
        <div className="segmented" role="group" aria-label="View">
          <button type="button" aria-pressed={view === "3d"} onClick={() => setView("3d")}><Box size={16}/> 3D view</button>
          <button type="button" aria-pressed={view === "plan"} onClick={() => setView("plan")}><MapIcon size={16}/> Floor plan</button>
        </div>
        {view === "3d" && <button type="button" className="button" onClick={() => setViewReset((count) => count + 1)}><Maximize size={16}/> Reset view</button>}
      </div>
      {view === "3d"
        ? <Suspense fallback={<p className="stage-loading">Loading the 3D view…</p>}>
          <ThreeRoom items={items} room={room} selected={selected} viewReset={viewReset} onSelect={setSelected} onMove={move}/>
        </Suspense>
        : <FloorPlan items={items} room={room} selected={selected} overlaps={overlaps} onSelect={setSelected} onMove={move} onRotate={rotate} onRemove={remove}/>}
      <p className="stage-hint">{view === "3d"
        ? "Drag furniture to move it. Drag anywhere else to look around."
        : <>Drag furniture to move it<span className="keyboard-only">, or select it and use the arrow keys. R rotates it</span>.</>}</p>
    </section>

    <aside className="panel panel-room" aria-label="Room and furniture">
      <section>
        <h2>Room</h2>
        <label className="field"><span>Room type</span>
          <select value={roomType} onChange={(event) => onRoomType(event.target.value)}>{ROOM_TYPES.map((type) => <option key={type}>{type}</option>)}</select>
        </label>
        <div className="field-pair">
          <NumberField label="Width (m)" value={room.width} min={ROOM_MIN} max={ROOM_MAX} onCommit={(width) => change((current) => resizeRoom(current, { width }))}/>
          <NumberField label="Depth (m)" value={room.depth} min={ROOM_MIN} max={ROOM_MAX} onCommit={(depth) => change((current) => resizeRoom(current, { depth }))}/>
        </div>
        <p className="note">Floor area {(room.width * room.depth).toFixed(1)} m²</p>
      </section>
      <section>
        <h2>Add furniture</h2>
        <div className="preset-grid">
          {PRESETS.map((preset) => {
            const fit = 34 / Math.max(preset.w, preset.d, 1);
            return <button type="button" key={preset.kind} aria-label={`Add ${preset.name.toLowerCase()}`} disabled={items.length >= MAX_ITEMS} onClick={() => {
              const id = newId(preset.kind);
              change((current) => addItem(current, preset, id));
              setSelected(id);
            }}>
              <svg viewBox="-20 -20 40 40" width="40" height="40" aria-hidden="true" style={{ "--item": preset.color } as React.CSSProperties}>
                <FurnitureSymbol kind={preset.kind} w={preset.w * fit} d={preset.d * fit}/>
              </svg>
              <span>{preset.name}</span>
            </button>;
          })}
        </div>
      </section>
    </aside>

    <aside className="panel panel-item" aria-label="Selected furniture">
      {item ? <section>
        <h2>Selected</h2>
        <label className="field"><span>Name</span>
          <input value={item.name} maxLength={60} onChange={(event) => patch({ name: event.target.value }, `name-${item.id}`)}
            onBlur={() => { if (!item.name.trim()) patch({ name: "Furniture" }); }}/>
        </label>
        {clash && <p className="alert alert-warning"><TriangleAlert size={16}/> <span>Overlaps {clash.join(" and ")}.</span></p>}
        <div className="field-pair">
          <NumberField label="Width (m)" value={item.w} min={ITEM_MIN} max={room.width} onCommit={(w) => patch({ w })}/>
          <NumberField label="Depth (m)" value={item.d} min={ITEM_MIN} max={room.depth} onCommit={(d) => patch({ d })}/>
          <NumberField label="From left wall (m)" value={item.x} min={0} max={room.width - item.w} onCommit={(x) => patch({ x })}/>
          <NumberField label="From back wall (m)" value={item.z} min={0} max={room.depth - item.d} onCommit={(z) => patch({ z })}/>
        </div>
        <fieldset className="swatches"><legend>Colour</legend>
          {COLORS.map((color) => <button type="button" key={color.value} aria-label={color.name} title={color.name} aria-pressed={item.color === color.value} style={{ background: color.value }} onClick={() => patch({ color: color.value })}/>)}
          <input type="color" aria-label="Custom colour" title="Custom colour" value={item.color} onChange={(event) => patch({ color: event.target.value }, `color-${item.id}`)}/>
        </fieldset>
        <div className="button-row">
          <button type="button" className="button" onClick={() => rotate(item.id)}><RotateCw size={16}/> Rotate</button>
          <button type="button" className="button" disabled={items.length >= MAX_ITEMS} onClick={() => {
            const id = newId("copy");
            change((current) => duplicateItem(current, item.id, id));
            setSelected(id);
          }}><Copy size={16}/> Duplicate</button>
          <button type="button" className="button button-danger" onClick={() => remove(item.id)}><Trash2 size={16}/> Remove</button>
        </div>
      </section> : <section>
        <h2>Selected</h2>
        <p className="note">Select a piece in the room or in the list to change its size, position and colour.</p>
      </section>}
      <section>
        <h2>In this room <span className="count">{items.length}</span></h2>
        {items.length === 0 && <p className="note">The room is empty. Add a first piece of furniture.</p>}
        <ul className="item-list">
          {items.map((entry) => <li key={entry.id}>
            <button type="button" aria-pressed={selected === entry.id} onClick={() => setSelected(entry.id)}>
              <span className="swatch" style={{ background: entry.color }}/>
              <span className="item-name">{entry.name}</span>
              {overlaps.has(entry.id) && <TriangleAlert size={14} className="clash-icon" aria-label="Overlaps other furniture"/>}
              <span className="item-size">{entry.w.toFixed(2)} × {entry.d.toFixed(2)}</span>
            </button>
          </li>)}
        </ul>
      </section>
    </aside>
  </div>;
}
