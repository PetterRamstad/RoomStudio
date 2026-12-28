import type { Kind } from "./layout";

/** Furniture drawn from above, the way an architect's plan shows it. Centred on 0,0 with the front downwards. */
export default function FurnitureSymbol({ kind, w, d }: { kind: Kind; w: number; d: number }) {
  const left = -w / 2, top = -d / 2;
  const outline = <rect className="symbol-fill" x={left} y={top} width={w} height={d} rx={kind === "rug" ? 2 : Math.min(w, d) * 0.08}/>;
  switch (kind) {
    case "sofa":
    case "armchair": {
      const arm = Math.min(w * 0.18, d * 0.2), back = d * 0.24;
      const seats = kind === "sofa" ? Math.max(2, Math.round(w / d)) : 1;
      const seat = (w - 2 * arm) / seats;
      return <>{outline}
        <path d={`M ${left + arm} ${-top} V ${top + back} H ${-left - arm} V ${-top}`}/>
        {Array.from({ length: seats - 1 }, (_, i) => <path key={i} d={`M ${left + arm + seat * (i + 1)} ${top + back} V ${-top}`}/>)}
      </>;
    }
    case "chair":
      return <>{outline}<path d={`M ${left} ${top + d * 0.18} H ${-left}`}/></>;
    case "bed": {
      const pillows = w > d * 0.6 ? 2 : 1;
      const width = (w * 0.88) / pillows;
      return <>{outline}
        {Array.from({ length: pillows }, (_, i) => <rect key={i} x={left + w * 0.06 + width * i + width * 0.05} y={top + d * 0.05} width={width * 0.9} height={d * 0.16} rx={d * 0.03}/>)}
        <path d={`M ${left} ${top + d * 0.3} H ${-left}`}/>
      </>;
    }
    case "wardrobe":
      return <>{outline}<path d={`M ${left} ${top} L ${-left} ${-top} M ${-left} ${top} L ${left} ${-top}`}/></>;
    case "shelf":
      return <>{outline}<path d={`M ${left + w / 3} ${top} V ${-top} M ${left + (2 * w) / 3} ${top} V ${-top}`}/></>;
    case "desk":
      return <>{outline}<path d={`M ${-left - w * 0.3} ${top} V ${-top}`}/></>;
    case "rug":
      return <>{outline}<rect x={left + w * 0.05} y={top + w * 0.05} width={w * 0.9} height={Math.max(0, d - w * 0.1)}/></>;
    case "plant": {
      const r = Math.min(w, d) / 2;
      return <><circle className="symbol-fill" r={r}/>
        <path d={[0, 60, 120].map((angle) => {
          const x = Math.cos((angle * Math.PI) / 180) * r * 0.75, y = Math.sin((angle * Math.PI) / 180) * r * 0.75;
          return `M ${-x} ${-y} L ${x} ${y}`;
        }).join(" ")}/>
      </>;
    }
    case "lamp": {
      const r = Math.min(w, d) / 2;
      return <><circle className="symbol-fill" r={r}/><circle r={r * 0.3}/></>;
    }
    default:
      return outline;
  }
}
