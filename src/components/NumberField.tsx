import { useEffect, useState } from "react";

type Props = { label: string; value: number; min: number; max: number; step?: number; onCommit: (value: number) => void };

const format = (value: number) => String(Math.round(value * 100) / 100);

/**
 * A measurement field that applies on Enter, on leaving the field, or with the arrow keys.
 * Applying on every keystroke would shrink a room to 1 m while someone types 12.
 * Accepts both 4.5 and 4,5.
 */
export default function NumberField({ label, value, min, max, step = 0.1, onCommit }: Props) {
  const [text, setText] = useState(format(value));
  useEffect(() => setText(format(value)), [value]);

  const read = () => {
    const parsed = Number(text.trim().replace(",", "."));
    return text.trim() && Number.isFinite(parsed) ? parsed : null;
  };
  const apply = (next: number | null) => {
    if (next === null || format(next) === format(value)) return setText(format(value));
    const limited = Math.min(Math.max(next, min), Math.max(min, max));
    setText(format(limited));
    onCommit(limited);
  };

  return <label className="field">
    <span>{label}</span>
    <input
      type="text" inputMode="decimal" autoComplete="off" value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => apply(read())}
      onKeyDown={(event) => {
        if (event.key === "Enter") apply(read());
        if (event.key === "Escape") setText(format(value));
        if (event.key === "ArrowUp" || event.key === "ArrowDown") {
          event.preventDefault();
          apply(Math.round(((read() ?? value) + (event.key === "ArrowUp" ? step : -step)) * 100) / 100);
        }
      }}
    />
  </label>;
}
