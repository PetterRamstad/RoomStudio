import { useEffect, useRef, useState } from "react";

type Point = { x: number; y: number };
type Stroke = { points: Point[]; width: number };
type CursorPosition = { x: number; y: number } | null;

type Props = {
  imageDataUrl: string;
  onMaskChange: (maskDataUrl: string | null) => void;
};

const MAX_HISTORY_STROKES = 40;

export default function ImageMaskEditor({ imageDataUrl, onMaskChange }: Props) {
  const imageRef = useRef<HTMLImageElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);
  const maskRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const lastPointRef = useRef<Point | null>(null);
  const activeStrokeRef = useRef<Stroke | null>(null);
  const strokesRef = useRef<Stroke[]>([]);
  const redoRef = useRef<Stroke[]>([]);
  const [brushSize, setBrushSize] = useState(36);
  const [overlayOpacity, setOverlayOpacity] = useState(48);
  const [hasPaint, setHasPaint] = useState(false);
  const [undoCount, setUndoCount] = useState(0);
  const [redoCount, setRedoCount] = useState(0);
  const [cursorPosition, setCursorPosition] = useState<CursorPosition>(null);

  useEffect(() => {
    const image = imageRef.current;
    const overlay = overlayRef.current;
    const mask = maskRef.current;
    if (!image || !overlay || !mask) return;

    const setup = () => {
      overlay.width = mask.width = image.naturalWidth;
      overlay.height = mask.height = image.naturalHeight;
      const maskContext = mask.getContext("2d");
      const overlayContext = overlay.getContext("2d");
      if (!maskContext || !overlayContext) return;
      strokesRef.current = [];
      redoRef.current = [];
      activeStrokeRef.current = null;
      lastPointRef.current = null;
      drawingRef.current = false;
      maskContext.fillStyle = "#000";
      maskContext.fillRect(0, 0, mask.width, mask.height);
      overlayContext.clearRect(0, 0, overlay.width, overlay.height);
      setHasPaint(false);
      setUndoCount(0);
      setRedoCount(0);
      setCursorPosition(null);
      onMaskChange(null);
    };

    if (image.complete && image.naturalWidth) setup();
    else image.addEventListener("load", setup, { once: true });
    return () => image.removeEventListener("load", setup);
  }, [imageDataUrl, onMaskChange]);

  function point(event: React.PointerEvent<HTMLCanvasElement>) {
    const canvas = overlayRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    return {
      x: (event.clientX - rect.left) * canvas.width / rect.width,
      y: (event.clientY - rect.top) * canvas.height / rect.height,
      scale: canvas.width / rect.width,
      displayX: event.clientX - rect.left,
      displayY: event.clientY - rect.top,
    };
  }

  function updateCursor(event: React.PointerEvent<HTMLCanvasElement>) {
    const p = point(event);
    if (p) setCursorPosition({ x: p.displayX, y: p.displayY });
  }

  function drawStroke(
    context: CanvasRenderingContext2D,
    stroke: Stroke,
    color: string,
  ) {
    if (!stroke.points.length) return;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.lineWidth = stroke.width;
    context.strokeStyle = color;
    context.beginPath();
    context.moveTo(stroke.points[0].x, stroke.points[0].y);
    for (let i = 1; i < stroke.points.length; i += 1) {
      context.lineTo(stroke.points[i].x, stroke.points[i].y);
    }
    if (stroke.points.length === 1) {
      context.lineTo(stroke.points[0].x + 0.01, stroke.points[0].y + 0.01);
    }
    context.stroke();
  }

  function renderStrokes() {
    const overlay = overlayRef.current;
    const mask = maskRef.current;
    if (!overlay || !mask) return false;
    const overlayContext = overlay.getContext("2d");
    const maskContext = mask.getContext("2d");
    if (!overlayContext || !maskContext) return false;

    overlayContext.clearRect(0, 0, overlay.width, overlay.height);
    maskContext.fillStyle = "#000";
    maskContext.fillRect(0, 0, mask.width, mask.height);
    for (const stroke of strokesRef.current) {
      drawStroke(overlayContext, stroke, `rgba(240, 60, 60, ${overlayOpacity / 100})`);
      drawStroke(maskContext, stroke, "#fff");
    }
    return true;
  }

  function publishMask() {
    const mask = maskRef.current;
    if (!mask || !renderStrokes()) return;
    const painted = strokesRef.current.length > 0;
    setHasPaint(painted);
    onMaskChange(painted ? mask.toDataURL("image/png") : null);
  }

  function start(event: React.PointerEvent<HTMLCanvasElement>) {
    if (event.button !== 0) return;
    const canvas = overlayRef.current;
    const mask = maskRef.current;
    const p = point(event);
    if (!canvas || !mask || !p) return;

    const overlayContext = canvas.getContext("2d");
    const maskContext = mask.getContext("2d");
    if (!overlayContext || !maskContext) {
      drawingRef.current = false;
      activeStrokeRef.current = null;
      return;
    }

    event.preventDefault();
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch {
      // Pointer capture can fail if the browser has already cancelled this pointer.
    }
    drawingRef.current = true;
    redoRef.current = [];
    setRedoCount(0);
    const stroke: Stroke = {
      points: [{ x: p.x, y: p.y }],
      width: brushSize * p.scale,
    };
    activeStrokeRef.current = stroke;
    lastPointRef.current = { x: p.x, y: p.y };
    drawStroke(overlayContext, stroke, `rgba(240, 60, 60, ${overlayOpacity / 100})`);
    drawStroke(maskContext, stroke, "#fff");
    setCursorPosition({ x: p.displayX, y: p.displayY });
  }

  function move(event: React.PointerEvent<HTMLCanvasElement>) {
    const p = point(event);
    if (!p) return;
    setCursorPosition({ x: p.displayX, y: p.displayY });
    if (!drawingRef.current) return;

    const canvas = overlayRef.current;
    const mask = maskRef.current;
    const overlayContext = canvas?.getContext("2d");
    const maskContext = mask?.getContext("2d");
    const previous = lastPointRef.current;
    const activeStroke = activeStrokeRef.current;
    if (!canvas || !mask || !overlayContext || !maskContext || !previous || !activeStroke) {
      finish();
      return;
    }

    const dx = p.x - previous.x;
    const dy = p.y - previous.y;
    if (dx * dx + dy * dy < 0.25) return;
    const next = { x: p.x, y: p.y };
    activeStroke.points.push(next);
    overlayContext.lineCap = maskContext.lineCap = "round";
    overlayContext.lineJoin = maskContext.lineJoin = "round";
    overlayContext.lineWidth = maskContext.lineWidth = activeStroke.width;
    overlayContext.strokeStyle = `rgba(240, 60, 60, ${overlayOpacity / 100})`;
    maskContext.strokeStyle = "#fff";
    overlayContext.beginPath();
    overlayContext.moveTo(previous.x, previous.y);
    overlayContext.lineTo(next.x, next.y);
    overlayContext.stroke();
    maskContext.beginPath();
    maskContext.moveTo(previous.x, previous.y);
    maskContext.lineTo(next.x, next.y);
    maskContext.stroke();
    lastPointRef.current = next;
  }

  function finish(event?: React.PointerEvent<HTMLCanvasElement>) {
    if (!drawingRef.current) return;
    const canvas = overlayRef.current;
    drawingRef.current = false;
    lastPointRef.current = null;
    const stroke = activeStrokeRef.current;
    activeStrokeRef.current = null;
    if (canvas && event && canvas.hasPointerCapture(event.pointerId)) {
      try { canvas.releasePointerCapture(event.pointerId); } catch { /* already released */ }
    }
    if (!stroke || stroke.points.length === 0) return;

    strokesRef.current = [...strokesRef.current, stroke].slice(-MAX_HISTORY_STROKES);
    redoRef.current = [];
    setUndoCount(strokesRef.current.length);
    setRedoCount(0);
    setHasPaint(true);
    const mask = maskRef.current;
    if (mask) onMaskChange(mask.toDataURL("image/png"));
  }

  function undo() {
    if (!strokesRef.current.length || drawingRef.current) return;
    const next = strokesRef.current.slice();
    const stroke = next.pop();
    if (stroke) redoRef.current = [...redoRef.current, stroke];
    strokesRef.current = next;
    if (!renderStrokes()) return;
    setUndoCount(next.length);
    setRedoCount(redoRef.current.length);
    publishMask();
  }

  function redo() {
    if (!redoRef.current.length || drawingRef.current) return;
    const next = redoRef.current.slice();
    const stroke = next.pop();
    if (stroke) strokesRef.current = [...strokesRef.current, stroke].slice(-MAX_HISTORY_STROKES);
    redoRef.current = next;
    if (!renderStrokes()) return;
    setUndoCount(strokesRef.current.length);
    setRedoCount(next.length);
    publishMask();
  }

  function clearMask() {
    drawingRef.current = false;
    activeStrokeRef.current = null;
    lastPointRef.current = null;
    strokesRef.current = [];
    redoRef.current = [];
    if (!renderStrokes()) return;
    setHasPaint(false);
    setUndoCount(0);
    setRedoCount(0);
    onMaskChange(null);
  }

  function handleOpacityChange(value: number) {
    setOverlayOpacity(value);
    // State updates are asynchronous, so repaint here with the selected opacity.
    const overlay = overlayRef.current;
    const mask = maskRef.current;
    if (!overlay || !mask) return;
    const overlayContext = overlay.getContext("2d");
    const maskContext = mask.getContext("2d");
    if (!overlayContext || !maskContext) return;
    overlayContext.clearRect(0, 0, overlay.width, overlay.height);
    maskContext.fillStyle = "#000";
    maskContext.fillRect(0, 0, mask.width, mask.height);
    strokesRef.current.forEach((stroke) => {
      drawStroke(overlayContext, stroke, `rgba(240, 60, 60, ${value / 100})`);
      drawStroke(maskContext, stroke, "#fff");
    });
  }

  const canUndo = undoCount > 0 && !drawingRef.current;
  const canRedo = redoCount > 0 && !drawingRef.current;

  return <div className="image-mask-editor">
    <div className="mask-toolbar">
      <label>
        Brush
        <input aria-label="Brush diameter" type="range" min="8" max="100" step="4" value={brushSize} onChange={e => setBrushSize(Number(e.target.value))} />
        <span>{brushSize}px</span>
      </label>
      <label>
        Overlay
        <input aria-label="Mask overlay opacity" type="range" min="15" max="75" step="5" value={overlayOpacity} onChange={e => handleOpacityChange(Number(e.target.value))} />
        <span>{overlayOpacity}%</span>
      </label>
      <div className="mask-history-controls">
        <button type="button" onClick={undo} disabled={!canUndo} aria-label="Undo last mask stroke">Undo</button>
        <button type="button" onClick={redo} disabled={!canRedo} aria-label="Redo mask stroke">Redo</button>
        <button type="button" onClick={clearMask}>Clear</button>
      </div>
    </div>
    <div className="mask-image-frame">
      <img ref={imageRef} src={imageDataUrl} alt="Room to edit" draggable={false} />
      <canvas
        ref={overlayRef}
        aria-label="Paint the furniture to replace"
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={finish}
        onPointerCancel={finish}
        onLostPointerCapture={finish}
        onPointerLeave={() => { if (!drawingRef.current) setCursorPosition(null); }}
      />
      {cursorPosition && <span
        className="mask-brush-cursor"
        aria-hidden="true"
        style={{ left: cursorPosition.x, top: cursorPosition.y, width: brushSize, height: brushSize }}
      />}
    </div>
    <canvas ref={maskRef} hidden />
    <small role="status">
      {hasPaint
        ? `Mask ready. Red shows the area SwarmUI will inpaint. Up to ${MAX_HISTORY_STROKES} recent strokes can be undone.`
        : "Paint over the furniture you want to replace. Only the painted area is selected."}
    </small>
  </div>;
}
