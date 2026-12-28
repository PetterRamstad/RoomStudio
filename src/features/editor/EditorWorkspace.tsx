import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ImagePlus, Trash2, WandSparkles } from "lucide-react";
import { requestJson } from "../../api/client";
import { STYLES } from "../../project";
import type { Layout } from "../planner/layout";
import ImageMaskEditor from "./ImageMaskEditor";
import ResultReview from "./ResultReview";
import RoomStudioWorkflow from "./RoomStudioWorkflow";
import ViewpointPanel from "./ViewpointPanel";

export type Connection = "demo" | "checking" | "online" | "offline";
type Props = {
  apiBase: string; connection: Connection; onConnection: (connection: Connection) => void;
  layout: Layout; roomType: string; style: string; onStyle: (value: string) => void;
  brief: string; onBrief: (value: string) => void;
};

const SETUP_URL = "https://github.com/PetterRamstad/RoomStudio#windows-setup";
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];
/** Matches the server's default limit per image (ROOMSTUDIO_MAX_UPLOAD_BYTES). */
const MAX_PHOTO_BYTES = 15 * 1024 * 1024;

export default function EditorWorkspace({ apiBase, connection, onConnection, layout, roomType, style, onStyle, brief, onBrief }: Props) {
  const [photo, setPhoto] = useState<string | null>(null);
  const [mask, setMask] = useState<string | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [showResult, setShowResult] = useState(false);
  const [target, setTarget] = useState("");
  const [replacement, setReplacement] = useState("");
  const [busy, setBusy] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const [dropping, setDropping] = useState(false);
  const [apiToken, setApiToken] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const stage = useRef<HTMLElement>(null);
  const replacementField = useRef<HTMLTextAreaElement>(null);
  const handleMask = useCallback((value: string | null) => setMask(value), []);

  const showGenerated = useCallback((image: string) => {
    setResult(image);
    setShowResult(true);
  }, []);
  // On a phone the button sits below the photo, so bring the new image into view.
  useEffect(() => {
    if (!result) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    stage.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  }, [result]);

  function choosePhoto(file?: File) {
    if (fileInput.current) fileInput.current.value = "";
    if (!file) return;
    if (!IMAGE_TYPES.includes(file.type)) return setMessage({ text: "Choose a JPG, PNG or WebP photo.", error: true });
    if (file.size > MAX_PHOTO_BYTES) return setMessage({ text: "This photo is larger than 15 MB. Choose a smaller one.", error: true });
    const reader = new FileReader();
    reader.onload = () => {
      setPhoto(String(reader.result));
      setMask(null); setRoomId(null); setResult(null); setShowResult(false); setMessage(null);
    };
    reader.onerror = () => setMessage({ text: "The browser could not read this photo. Try another file.", error: true });
    reader.readAsDataURL(file);
  }
  function removePhoto() {
    setPhoto(null); setMask(null); setRoomId(null); setResult(null); setShowResult(false); setMessage(null);
  }

  async function generate() {
    setBusy(true);
    setSeconds(0);
    setMessage(null);
    const started = Date.now();
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    try {
      const data = await requestJson<{ imageUrl?: string; imageDataUrl?: string; message?: string }>(`${apiBase}/api/design/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: photo ? replacement.trim() : brief.trim(), style, roomType,
          dimensions: layout.room,
          items: layout.items.map(({ id, name, x, z, w, d, color }) => ({ id, name, x, z, w, d, color })),
          sourceImage: photo, maskImage: photo ? mask : null,
          targetFurniture: target.trim() || "furniture",
        }),
      }, apiToken);
      const image = data.imageUrl || data.imageDataUrl;
      if (!image) throw new Error("The server finished without returning an image.");
      showGenerated(image);
      setMessage({ text: data.message || "The image is ready.", error: false });
    } catch (cause) {
      setMessage({ text: cause instanceof Error ? cause.message : "Could not reach the local server.", error: true });
    } finally {
      window.clearInterval(timer);
      setBusy(false);
    }
  }

  const missing = !apiBase ? "Generating needs the local RoomStudio server."
    : photo && !mask ? "Paint over the furniture first."
    : photo && !replacement.trim() ? "Describe the new furniture first."
    : !photo && !brief.trim() ? "Describe the room first."
    : "";
  const status = {
    demo: "Demo mode: no server is set up",
    checking: "Looking for the local server…",
    online: "Connected to the local server",
    offline: "The local server is not answering",
  }[connection];
  const viewingResult = Boolean(result) && showResult;

  return <div className="editor">
    <section className="stage editor-stage" aria-label="Photo" ref={stage}
      onDragOver={(event) => { if (event.dataTransfer.types.includes("Files")) { event.preventDefault(); setDropping(true); } }}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDropping(false); }}
      onDrop={(event) => { event.preventDefault(); setDropping(false); choosePhoto(event.dataTransfer.files[0]); }}
    >
      {result && <div className="stage-bar">
        <div className="segmented" role="group" aria-label="Photo view">
          <button type="button" aria-pressed={!viewingResult} onClick={() => setShowResult(false)}>{photo ? "Your photo" : "Add a photo"}</button>
          <button type="button" aria-pressed={viewingResult} onClick={() => setShowResult(true)}>Result</button>
        </div>
      </div>}
      <input ref={fileInput} type="file" accept="image/png,image/jpeg,image/webp" hidden aria-label="Room photo" onChange={(event) => choosePhoto(event.target.files?.[0])}/>
      {photo
        // Stays mounted while the result is showing, so the painted strokes are still there afterwards.
        ? <div className="mask-stage" hidden={viewingResult}><ImageMaskEditor imageDataUrl={photo} onMaskChange={handleMask}/></div>
        : !viewingResult && <button type="button" className={`dropzone${dropping ? " dropping" : ""}`} onClick={() => fileInput.current?.click()}>
          <ImagePlus size={32} strokeWidth={1.5}/>
          <strong>Add a photo of your room</strong>
          <span>Drop it here or click to choose. JPG, PNG or WebP, up to 15 MB.</span>
        </button>}
      {viewingResult && result && <ResultReview photo={photo} result={result}
        onReviseMask={() => setShowResult(false)}
        onReviseText={() => { replacementField.current?.scrollIntoView({ block: "center" }); replacementField.current?.focus(); }}/>}
    </section>

    <aside className="panel panel-editor" aria-label="Replacement steps">
      <div className={`connection connection-${connection}`} role="status">
        <strong>{status}</strong>
        {connection === "demo" && <p>You can add and mark a photo here. Generating images needs RoomStudio running on your own computer. <a href={SETUP_URL} target="_blank" rel="noreferrer">Read the setup guide</a></p>}
        {connection === "offline" && <p>Start the RoomStudio server, then use Connection below to check again.</p>}
      </div>

      <ol className="steps">
        <li className={photo ? "done" : ""}>
          <h2>Add a photo {photo && <Check size={16} aria-label="Done"/>}</h2>
          {photo ? <div className="photo-row">
            <img src={photo} alt="Current source room photo"/>
            <div className="button-column">
              <button type="button" className="button" onClick={() => fileInput.current?.click()}>Change photo</button>
              <button type="button" className="button" aria-label="Remove uploaded room photo" onClick={removePhoto}><Trash2 size={16}/> Remove</button>
            </div>
          </div> : <p className="note">Your original photo is never changed.</p>}
        </li>
        <li className={mask ? "done" : ""}>
          <h2>Mark the furniture {mask && <Check size={16} aria-label="Done"/>}</h2>
          <p className="note mask-status" role="status">{mask ? "Marked area ready" : photo ? "Paint over the one piece you want to replace" : "You will paint over the piece you want to replace"}</p>
        </li>
        <li>
          <h2>Describe the new one</h2>
          <label className="field"><span>What are you replacing?</span>
            <input value={target} maxLength={120} onChange={(event) => setTarget(event.target.value)} placeholder="Sofa" disabled={!photo}/>
          </label>
          <label className="field"><span>Replace it with</span>
            <textarea ref={replacementField} rows={3} maxLength={4000} value={replacement} onChange={(event) => setReplacement(event.target.value)} placeholder="A compact three-seat sofa in light beige linen with oak legs" disabled={!photo}/>
          </label>
          <label className="field"><span>Style</span>
            <select value={style} onChange={(event) => onStyle(event.target.value)}>{STYLES.map((name) => <option key={name}>{name}</option>)}</select>
          </label>
        </li>
      </ol>

      {photo && <GenerateButton label="Replace marked furniture" busy={busy} seconds={seconds} disabled={Boolean(missing)} missing={missing} onClick={generate}/>}
      {message && <p className={`alert ${message.error ? "alert-error" : "alert-info"}`} role={message.error ? "alert" : "status"}>{message.text}</p>}

      {!photo && <details className="tool">
        <summary><WandSparkles size={16}/> No photo? Use your floor plan</summary>
        <div className="tool-body">
          <p className="note">Makes an image of a {roomType.toLowerCase()} with the {layout.items.length} pieces from the planner. The model treats the positions as guidance, so the image will not match the plan exactly.</p>
          <label className="field"><span>Describe the room</span>
            <textarea rows={3} maxLength={4000} value={brief} onChange={(event) => onBrief(event.target.value)}/>
          </label>
          <GenerateButton label="Generate design" busy={busy} seconds={seconds} disabled={Boolean(missing)} missing={missing} onClick={generate}/>
        </div>
      </details>}

      <RoomStudioWorkflow
        apiBase={apiBase} apiToken={apiToken} onApiTokenChange={setApiToken} onConnection={onConnection}
        roomId={roomId} onRoomIdChange={setRoomId} sourceImage={photo} manualMaskImage={mask} roomType={roomType}
        selectedFurniture={target.trim() || "furniture"} onTargetFurniture={setTarget}
        prompt={replacement.trim() || `Replace the ${target.trim() || "marked furniture"} with the selected product.`}
        style={style} generatedResult={result} onGeneratedResult={showGenerated}/>
      <ViewpointPanel apiBase={apiBase} apiToken={apiToken} photo={photo} result={result} roomId={roomId} onRoomId={setRoomId} roomType={roomType}/>
    </aside>
  </div>;
}

function GenerateButton({ label, busy, seconds, disabled, missing, onClick }: {
  label: string; busy: boolean; seconds: number; disabled: boolean; missing: string; onClick: () => void;
}) {
  return <div className="generate">
    <button type="button" className="button button-primary button-large" onClick={onClick} disabled={busy || disabled}>
      {busy ? `Generating… ${seconds} s` : label}
    </button>
    {missing && !busy && <p className="note">{missing}</p>}
  </div>;
}
