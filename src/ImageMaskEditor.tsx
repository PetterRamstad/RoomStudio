import { useEffect, useRef, useState } from "react";

type Props = {
  imageDataUrl: string;
  onMaskChange: (maskDataUrl: string | null) => void;
};

export default function ImageMaskEditor({ imageDataUrl, onMaskChange }: Props) {
  const imageRef = useRef<HTMLImageElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);
  const maskRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const [brushSize, setBrushSize] = useState(36);
  const [hasPaint, setHasPaint] = useState(false);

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
      maskContext.fillStyle = "#000";
      maskContext.fillRect(0, 0, mask.width, mask.height);
      overlayContext.clearRect(0, 0, overlay.width, overlay.height);
      setHasPaint(false);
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
    return {
      x: (event.clientX - rect.left) * canvas.width / rect.width,
      y: (event.clientY - rect.top) * canvas.height / rect.height,
      scale: canvas.width / rect.width,
    };
  }

  function start(event: React.PointerEvent<HTMLCanvasElement>) {
    const canvas = overlayRef.current;
    const mask = maskRef.current;
    const p = point(event);
    if (!canvas || !mask || !p) return;
    drawingRef.current = true;
    canvas.setPointerCapture(event.pointerId);
    const overlayContext = canvas.getContext("2d");
    const maskContext = mask.getContext("2d");
    if (!overlayContext || !maskContext) return;
    overlayContext.lineCap = maskContext.lineCap = "round";
    overlayContext.lineJoin = maskContext.lineJoin = "round";
    overlayContext.lineWidth = maskContext.lineWidth = brushSize * p.scale;
    overlayContext.strokeStyle = "rgba(240, 60, 60, 0.48)";
    maskContext.strokeStyle = "#fff";
    overlayContext.beginPath(); overlayContext.moveTo(p.x, p.y); overlayContext.lineTo(p.x + 0.01, p.y + 0.01); overlayContext.stroke();
    maskContext.beginPath(); maskContext.moveTo(p.x, p.y); maskContext.lineTo(p.x + 0.01, p.y + 0.01); maskContext.stroke();
  }

  function move(event: React.PointerEvent<HTMLCanvasElement>) {
    if (!drawingRef.current) return;
    const canvas = overlayRef.current;
    const mask = maskRef.current;
    const p = point(event);
    if (!canvas || !mask || !p) return;
    const overlayContext = canvas.getContext("2d");
    const maskContext = mask.getContext("2d");
    if (!overlayContext || !maskContext) return;
    overlayContext.lineWidth = maskContext.lineWidth = brushSize * p.scale;
    const prev = (canvas as HTMLCanvasElement & { _lastPoint?: { x: number; y: number } })._lastPoint;
    if (prev) {
      overlayContext.beginPath(); overlayContext.moveTo(prev.x, prev.y); overlayContext.lineTo(p.x, p.y); overlayContext.stroke();
      maskContext.beginPath(); maskContext.moveTo(prev.x, prev.y); maskContext.lineTo(p.x, p.y); maskContext.stroke();
    }
    (canvas as HTMLCanvasElement & { _lastPoint?: { x: number; y: number } })._lastPoint = { x: p.x, y: p.y };
  }

  function finish(event?: React.PointerEvent<HTMLCanvasElement>) {
    const canvas = overlayRef.current;
    const mask = maskRef.current;
    if (!drawingRef.current || !canvas || !mask) return;
    drawingRef.current = false;
    (canvas as HTMLCanvasElement & { _lastPoint?: { x: number; y: number } })._lastPoint = undefined;
    if (event && canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
    setHasPaint(true);
    onMaskChange(mask.toDataURL("image/png"));
  }

  function clearMask() {
    const overlay = overlayRef.current;
    const mask = maskRef.current;
    if (!overlay || !mask) return;
    overlay.getContext("2d")?.clearRect(0, 0, overlay.width, overlay.height);
    const context = mask.getContext("2d");
    if (context) { context.fillStyle = "#000"; context.fillRect(0, 0, mask.width, mask.height); }
    setHasPaint(false);
    onMaskChange(null);
  }

  return <div className="image-mask-editor">
    <div className="mask-toolbar">
      <label>Brush <input type="range" min="8" max="100" step="4" value={brushSize} onChange={e=>setBrushSize(Number(e.target.value))}/><span>{brushSize}px</span></label>
      <button type="button" onClick={clearMask}>Clear mask</button>
    </div>
    <div className="mask-image-frame">
      <img ref={imageRef} src={imageDataUrl} alt="Room to edit" draggable={false}/>
      <canvas ref={overlayRef} aria-label="Paint the furniture to replace" onPointerDown={start} onPointerMove={move} onPointerUp={finish} onPointerCancel={()=>finish()} onPointerLeave={()=>{if(drawingRef.current)finish();}}/>
    </div>
    <canvas ref={maskRef} hidden/>
    <small>{hasPaint ? "Red overlay marks the area SwarmUI will inpaint." : "Paint over the furniture you want to replace."}</small>
  </div>;
}
