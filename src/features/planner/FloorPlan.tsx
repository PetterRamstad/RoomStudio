import { useEffect, useRef, useState } from "react";
import FurnitureSymbol from "./FurnitureSymbol";
import { kindOf, snapPosition, type Item, type Room } from "./layout";

type Props = {
  items: Item[];
  room: Room;
  selected: string;
  overlaps: Map<string, string[]>;
  onSelect: (id: string) => void;
  onMove: (id: string, position: { x: number; z: number }, gesture: string) => void;
  onRotate: (id: string) => void;
  onRemove: (id: string) => void;
};

const metres = (value: number) => value.toFixed(2);
const WALL = 10;

export default function FloorPlan({ items, room, selected, overlaps, onSelect, onMove, onRotate, onRemove }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 800, height: 560 });
  const drag = useRef<{ id: string; pointer: number; x: number; y: number; itemX: number; itemZ: number; gesture: string } | null>(null);

  // Drawing at the real pixel size keeps text and line widths the same for every room size.
  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const observer = new ResizeObserver(() => {
      if (element.clientWidth && element.clientHeight) setSize({ width: element.clientWidth, height: element.clientHeight });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const padX = 58, padTop = 78, padBottom = 62;
  const scale = Math.max(8, Math.min((size.width - 2 * padX) / room.width, (size.height - padTop - padBottom) / room.depth));
  const w = room.width * scale, h = room.depth * scale;
  const ox = (size.width - w) / 2, oy = padTop + Math.max(0, (size.height - padTop - padBottom - h) / 2);
  const active = items.find((item) => item.id === selected);

  const nudge = (event: React.KeyboardEvent, item: Item) => {
    const step = event.shiftKey ? 0.5 : 0.05;
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
    };
    const key = event.key.toLowerCase();
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (moves[event.key]) onMove(item.id, { x: item.x + moves[event.key][0], z: item.z + moves[event.key][1] }, `keys-${item.id}`);
    else if (key === "r") onRotate(item.id);
    else if (key === "delete" || key === "backspace") onRemove(item.id);
    else if (key === "enter" || key === " ") onSelect(item.id);
    else return;
    event.preventDefault();
  };

  const renderItem = (item: Item) => {
    const facing = item.facing ?? 0;
    const pw = item.w * scale, pd = item.d * scale;
    const turned = facing % 2 === 1;
    const kind = kindOf(item);
    const clash = overlaps.get(item.id);
    const fits = pw > item.name.length * 7 + 8 && pd > 22;
    return <g
      key={item.id} tabIndex={0} role="button" aria-pressed={selected === item.id}
      aria-label={`${item.name}, ${metres(item.w)} by ${metres(item.d)} metres, ${metres(item.x)} from the left wall, ${metres(item.z)} from the back wall${clash ? `, overlaps ${clash.join(" and ")}` : ""}`}
      className={`plan-item${selected === item.id ? " selected" : ""}${clash ? " clash" : ""}`}
      transform={`translate(${ox + (item.x + item.w / 2) * scale} ${oy + (item.z + item.d / 2) * scale})`}
      onFocus={() => onSelect(item.id)}
      onKeyDown={(event) => nudge(event, item)}
      onPointerDown={(event) => {
        if (event.button !== 0 || drag.current) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        onSelect(item.id);
        drag.current = { id: item.id, pointer: event.pointerId, x: event.clientX, y: event.clientY, itemX: item.x, itemZ: item.z, gesture: `drag-${Date.now()}` };
      }}
      onPointerMove={(event) => {
        const start = drag.current;
        if (!start || start.id !== item.id || start.pointer !== event.pointerId) return;
        onMove(item.id, snapPosition(item, room, start.itemX + (event.clientX - start.x) / scale, start.itemZ + (event.clientY - start.y) / scale), start.gesture);
      }}
      onPointerUp={() => { drag.current = null; }}
      onPointerCancel={() => { drag.current = null; }}
    >
      <title>{item.name}</title>
      <g transform={`rotate(${facing * 90})`} style={{ "--item": item.color } as React.CSSProperties}>
        <FurnitureSymbol kind={kind} w={turned ? pd : pw} d={turned ? pw : pd}/>
      </g>
      {fits && <text className="plan-label" textAnchor={kind === "rug" ? "start" : "middle"} x={kind === "rug" ? 14 - pw / 2 : 0} y={kind === "rug" ? pd / 2 - 14 : 4.5}>{item.name}</text>}
    </g>;
  };

  const tape = (part: "line" | "tag") => active && <g className="tape" aria-hidden="true">
    {part === "tag" && <rect className="tape-outline" x={ox + active.x * scale - 5} y={oy + active.z * scale - 5} width={active.w * scale + 10} height={active.d * scale + 10}/>}
    <Tape part={part} from={ox} to={ox + active.x * scale} at={oy + (active.z + active.d / 2) * scale} value={active.x}/>
    <Tape part={part} from={ox + (active.x + active.w) * scale} to={ox + w} at={oy + (active.z + active.d / 2) * scale} value={room.width - active.x - active.w}/>
    <Tape part={part} vertical from={oy} to={oy + active.z * scale} at={ox + (active.x + active.w / 2) * scale} value={active.z}/>
    <Tape part={part} vertical from={oy + (active.z + active.d) * scale} to={oy + h} at={ox + (active.x + active.w / 2) * scale} value={room.depth - active.z - active.d}/>
  </g>;

  // Order matters: rugs lie under everything, and the tape runs under the other furniture.
  return <div className="plan" ref={host}>
    <svg className="plan-svg" viewBox={`0 0 ${size.width} ${size.height}`} role="group" aria-label={`Floor plan, ${metres(room.width)} by ${metres(room.depth)} metres`}>
      <defs>
        <pattern id="plan-grid" width={scale / 2} height={scale / 2} patternUnits="userSpaceOnUse" x={ox} y={oy}>
          <path className="plan-grid-line" d={`M ${scale / 2} 0 L 0 0 0 ${scale / 2}`}/>
        </pattern>
      </defs>
      <rect className="plan-floor" x={ox} y={oy} width={w} height={h}/>
      <rect x={ox} y={oy} width={w} height={h} fill="url(#plan-grid)"/>
      <path className="plan-wall" fillRule="evenodd" d={`M ${ox - WALL} ${oy - WALL} h ${w + 2 * WALL} v ${h + 2 * WALL} h ${-w - 2 * WALL} Z M ${ox} ${oy} v ${h} h ${w} v ${-h} Z`}/>
      <text className="plan-size" x={ox + w / 2} y={oy + h + WALL + 24} textAnchor="middle">{metres(room.width)} m</text>
      <text className="plan-size" textAnchor="middle" transform={`translate(${ox - WALL - 14} ${oy + h / 2}) rotate(-90)`}>{metres(room.depth)} m</text>

      {items.filter((item) => kindOf(item) === "rug").map(renderItem)}
      {active && kindOf(active) !== "rug" && tape("line")}
      {items.filter((item) => kindOf(item) !== "rug").map(renderItem)}
      {active && kindOf(active) === "rug" && tape("line")}
      {tape("tag")}
    </svg>
  </div>;
}

/** A measuring tape from the selected piece to a wall. Lines and labels are drawn in separate layers. */
function Tape({ part, from, to, at, value, vertical = false }: {
  part: "line" | "tag"; from: number; to: number; at: number; value: number; vertical?: boolean;
}) {
  if (value < 0.02) return null;
  if (part === "line") return <path className="tape-line" d={vertical ? `M ${at} ${from} V ${to}` : `M ${from} ${at} H ${to}`}/>;
  if (to - from < (vertical ? 24 : 48)) return null;
  const middle = (from + to) / 2;
  const [cx, cy] = vertical ? [at, middle] : [middle, at];
  return <>
    <rect className="tape-tag" x={cx - 21} y={cy - 10} width="42" height="20" rx="2"/>
    <text x={cx} y={cy + 4.5} textAnchor="middle">{metres(value)}</text>
  </>;
}
