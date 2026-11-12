import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Box, Camera, Check, ChevronDown, Download, ImagePlus, Layers3, LayoutGrid, Move3D, Plus, RefreshCw, Ruler, Sparkles, Upload, WandSparkles, X } from "lucide-react";
import type { Item } from "./ThreeRoom";
const ThreeRoom = lazy(() => import("./ThreeRoom"));
import ImageMaskEditor from "./ImageMaskEditor";
import RoomStudioWorkflow from "./RoomStudioWorkflow";
import GlbExperimentPanel from "./components/glb-experiment/GlbExperimentPanel";
import { ApiRequestError, requestBlob, requestJson, waitFor } from "./api/client";

const initialItems: Item[] = [
  {id:"sofa",name:"Sofa",x:1.0,z:0.7,w:2.2,d:.85,color:"#8f9b8a"},
  {id:"table",name:"Coffee table",x:1.55,z:1.8,w:1.1,d:.58,color:"#a98767"},
  {id:"chair",name:"Accent chair",x:4.0,z:1.0,w:.8,d:.8,color:"#c18d6b"},
  {id:"rug",name:"Rug",x:1.1,z:1.0,w:2.7,d:1.9,color:"#cfc4b3"},
  {id:"plant",name:"Plant",x:4.75,z:3.3,w:.45,d:.45,color:"#65785c"}
];
const styles = ["Scandinavian","Japandi","Modern","Industrial","Mid-century","Minimalist","Warm contemporary"];
const colors = ["#8f9b8a","#c18d6b","#a98767","#cfc4b3","#667b91","#b6a5c7"];

export default function App() {
  const [activeWorkspace,setActiveWorkspace] = useState<"planner"|"photo">("planner");
  const [tab,setTab] = useState<"3d"|"plan">("3d");
  const [items,setItems] = useState<Item[]>(initialItems);
  const [selected,setSelected] = useState("sofa");
  const [style,setStyle] = useState("Scandinavian");
  const [roomType,setRoomType] = useState("Living room");
  const [prompt,setPrompt] = useState("A calm Scandinavian living room with natural oak, linen textures, warm lighting and uncluttered surfaces.");
  const [roomWidth,setRoomWidth] = useState(5);
  const [roomDepth,setRoomDepth] = useState(4);
  const [photo,setPhoto] = useState<string|null>(null);
  const [roomId,setRoomId] = useState<string|null>(null);
  const [maskImage,setMaskImage] = useState<string|null>(null);
  const handleMaskChange = useCallback((value:string|null)=>setMaskImage(value),[]);
  const [result,setResult] = useState<string|null>(null);
  const [comparisonPosition,setComparisonPosition] = useState(50);
  const [imagePreview,setImagePreview] = useState<{src:string;title:string}|null>(null);
  const [status,setStatus] = useState("Ready to design");
  const [busy,setBusy] = useState(false);
  const [generationElapsedSeconds,setGenerationElapsedSeconds] = useState(0);
  const [apiMessage,setApiMessage] = useState("");
  const [apiToken,setApiToken] = useState("");
  const [spatialTrajectory,setSpatialTrajectory] = useState<"orbit"|"zoom"|"static">("orbit");
  const [spatialInputSource,setSpatialInputSource] = useState<"original"|"generated">("original");
  const [spatialBusy,setSpatialBusy] = useState(false);
  const [spatialJob,setSpatialJob] = useState<any>(null);
  const [spatialVideo,setSpatialVideo] = useState<string|null>(null);
  useEffect(() => () => {
    if (spatialVideo?.startsWith("blob:")) URL.revokeObjectURL(spatialVideo);
  }, [spatialVideo]);
  useEffect(() => () => {
    spatialAbortRef.current?.abort();
  }, []);
  useEffect(() => {
    if (!result) return;
    const timeout = window.setTimeout(() => {
      resultReviewRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 120);
    return () => window.clearTimeout(timeout);
  }, [result]);
  useEffect(() => {
    if (!imagePreview) return;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    imagePreviewCloseRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setImagePreview(null);
        return;
      }
      if (event.key !== "Tab") return;
      const dialog = document.querySelector(".image-preview-dialog");
      if (!dialog) return;
      const focusable = Array.from(dialog.querySelectorAll<HTMLElement>(
        'button:not([disabled]),a[href],input:not([disabled]),[tabindex]:not([tabindex="-1"])'
      ));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      previousFocusRef.current?.focus();
      previousFocusRef.current = null;
    };
  }, [imagePreview]);
  const fileInput = useRef<HTMLInputElement>(null);
  const resultReviewRef = useRef<HTMLElement|null>(null);
  const imagePreviewCloseRef = useRef<HTMLButtonElement|null>(null);
  const previousFocusRef = useRef<HTMLElement|null>(null);
  const spatialAbortRef = useRef<AbortController | null>(null);
  const selectedItem = items.find(i=>i.id===selected) ?? items[0];
  const apiBase = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/,"");
  const validItems = useMemo(()=>items.map(i=>({...i,x:Math.max(0,Math.min(roomWidth-i.w,i.x)),z:Math.max(0,Math.min(roomDepth-i.d,i.z))})),[items,roomWidth,roomDepth]);

  function updateItem(id:string, patch:Partial<Item>) {
    setItems(prev=>prev.map(i=>i.id===id?{...i,...patch}:i));
  }
  function addItem(name:string) {
    const id = `${name.toLowerCase().replace(/\W+/g,"-")}-${Date.now()}`;
    const w = name==="Bed"?2: name==="Wardrobe"?1.2: name==="Desk"?1.2:.7;
    const d = name === "Bed" ? 1.7 : name === "Wardrobe" ? 0.6 : 0.7;
    const item:Item={id,name,x:.25,z:.25,w:Math.min(w,roomWidth-.2),d:Math.min(d,roomDepth-.2),color:colors[items.length%colors.length]};
    setItems(prev=>[...prev,item]); setSelected(id);
  }
  function upload(file?:File) {
    if (!file) return;
    if (!file.type.startsWith("image/") && file.type!=="application/pdf") { setApiMessage("Please choose an image or PDF floor plan."); return; }
    if (file.type==="application/pdf") { setApiMessage("PDF upload is reserved for the floor-plan parser integration. For this prototype, upload a PNG or JPG."); return; }
    const reader = new FileReader(); reader.onload=()=>{setPhoto(String(reader.result));setMaskImage(null);setRoomId(null);setResult(null);}; reader.readAsDataURL(file);
    setApiMessage("");
  }
  async function generate() {
    if (!apiBase) {
      setStatus("Demo mode");
      setApiMessage("No local API configured. The editor works in demo mode. Set VITE_API_BASE_URL in .env.local, restart Vite, and start the local API.");
      setResult(null);
      return;
    }
    setBusy(true);
    setGenerationElapsedSeconds(0);
    const generationStartedAt = Date.now();
    const generationTimer = window.setInterval(() => {
      setGenerationElapsedSeconds(Math.floor((Date.now() - generationStartedAt) / 1000));
    }, 1000);
    setStatus("Sending design request…");
    setApiMessage("");
    try {
      const data = await requestJson<{
        imageUrl?: string;
        imageDataUrl?: string;
        message?: string;
      }>(`${apiBase}/api/design/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt, style, roomType,
          dimensions: { width: roomWidth, depth: roomDepth },
          items: validItems,
          sourceImage: photo,
          maskImage,
          targetFurniture: selectedItem?.name || "furniture",
        }),
      }, apiToken);
      if (data.imageUrl) setResult(data.imageUrl);
      else if (data.imageDataUrl) setResult(data.imageDataUrl);
      else throw new Error("The API response did not contain imageUrl or imageDataUrl.");
      setStatus("Design generated");
      setApiMessage(data.message || "Generation completed.");
    } catch (error) {
      setStatus("Backend request failed");
      setApiMessage(error instanceof Error ? error.message : "Could not reach your local backend.");
    } finally {
      window.clearInterval(generationTimer);
      setGenerationElapsedSeconds(Math.floor((Date.now() - generationStartedAt) / 1000));
      setBusy(false);
    }
  }

  async function waitForSpatialJob(jobId: string, signal: AbortSignal) {
    const deadline = Date.now() + 30 * 60 * 1000;
    let consecutiveErrors = 0;
    while (Date.now() < deadline) {
      let current: any;
      try {
        current = await requestJson<any>(
          `${apiBase}/api/spatial/inspatio/jobs/${encodeURIComponent(jobId)}`,
          { signal },
          apiToken,
        );
        consecutiveErrors = 0;
        setSpatialJob(current);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") throw error;
        if (error instanceof ApiRequestError && error.status < 500) throw error;
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          throw new Error(
            `Could not reconnect to InSpatio after five attempts. Job ${jobId} is retained and may still be running. Use Resume status polling to reconnect. Details: ${error instanceof Error ? error.message : "network error"}`,
          );
        }
        setApiMessage(`Temporary connection issue while checking job ${jobId}. Retrying (${consecutiveErrors}/5)…`);
        await waitFor(Math.min(2500 * (2 ** (consecutiveErrors - 1)), 10000), signal);
        continue;
      }

      if (current.state !== "queued" && current.state !== "running") return current;
      await waitFor(2500, signal);
    }
    setApiMessage(`Stopped polling after 30 minutes. Job ${jobId} is retained in the backend and may still be running. Resume status polling to reconnect.`);
    return null;
  }

  async function finishSpatialResult(current: any, signal: AbortSignal) {
    if (!current) return;
    if (current.state !== "completed") {
      if (current.state === "failed") {
        throw new Error(current.error || "InSpatio generation failed. Check the backend logs.");
      }
      return;
    }
    if (typeof current.resultUrl !== "string" || !current.resultUrl) {
      throw new Error("InSpatio marked the job completed but did not provide a result URL.");
    }
    const video = await requestBlob(`${apiBase}${current.resultUrl}`, apiToken, signal);
    setSpatialVideo(URL.createObjectURL(video));
    setApiMessage(`Viewpoint video completed in ${current.elapsedSeconds ?? "an unknown amount of time"} seconds.`);
  }

  async function watchSpatialJob(jobId: string, controller: AbortController) {
    try {
      const current = await waitForSpatialJob(jobId, controller.signal);
      await finishSpatialResult(current, controller.signal);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setApiMessage(`Stopped waiting for InSpatio job ${jobId}. The backend job may continue; its ID is retained so you can resume polling.`);
      } else {
        setApiMessage(error instanceof Error ? error.message : "Could not reach the InSpatio worker. The job ID is retained.");
      }
    } finally {
      if (spatialAbortRef.current === controller) spatialAbortRef.current = null;
      setSpatialBusy(false);
    }
  }

  async function exploreViewpoints() {
    if (!apiBase) {
      setApiMessage("Set VITE_API_BASE_URL and start the RoomStudio API to use InSpatio.");
      return;
    }
    const selectedSpatialImage = spatialInputSource === "generated" ? result : photo;
    if (!selectedSpatialImage) {
      setApiMessage(spatialInputSource === "generated" ? "There is no generated still image to use. Generate a room image first, or choose Original room photo." : "Upload a room photo before generating viewpoints.");
      return;
    }
    if (spatialInputSource === "generated" && !roomId) {
      setApiMessage("Save the room project first so the generated input can be stored as a separate room asset.");
      return;
    }
    spatialAbortRef.current?.abort();
    const controller = new AbortController();
    spatialAbortRef.current = controller;
    setSpatialBusy(true);
    setSpatialVideo(null);
    setSpatialJob(null);
    setApiMessage("");
    try {
      const initial = await requestJson<any>(`${apiBase}/api/spatial/inspatio/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sourceImage: selectedSpatialImage, inputSource: spatialInputSource, trajectory: spatialTrajectory, roomId: roomId || undefined, roomType }),
        signal: controller.signal,
      }, apiToken);
      setSpatialJob(initial);
      if (initial.roomId && !roomId) setRoomId(initial.roomId);
      await watchSpatialJob(initial.jobId, controller);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setApiMessage("Stopped waiting for the InSpatio start request. If the backend accepted the request before cancellation, its job may continue.");
      } else {
        setApiMessage(error instanceof Error ? error.message : "Could not start the InSpatio worker.");
      }
      if (spatialAbortRef.current === controller) spatialAbortRef.current = null;
      setSpatialBusy(false);
    }
  }

  async function resumeViewpoints() {
    const jobId = spatialJob?.jobId;
    if (!apiBase || typeof jobId !== "string" || !jobId || spatialBusy) return;
    spatialAbortRef.current?.abort();
    const controller = new AbortController();
    spatialAbortRef.current = controller;
    setSpatialBusy(true);
    setApiMessage("");
    await watchSpatialJob(jobId, controller);
  }

  function cancelSpatialPolling() {
    spatialAbortRef.current?.abort();
  }

  function downloadPlan() {
    const payload = {version:1,room:{width:roomWidth,depth:roomDepth,height:2.6,type:roomType,style},items:validItems,prompt};
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
    const a=document.createElement("a"); a.href=url; a.download="room-design.json"; a.click(); URL.revokeObjectURL(url);
  }

  return <main className={"app-shell workspace-mode-" + activeWorkspace}>
    <header className="topbar">
      <a className="brand" href="#"><span className="brand-mark"><Layers3 size={19}/></span><span>room<span className="brand-light">lab</span></span><span className="beta">LOCAL GPU</span></a>
      <div className="top-middle" role="status" aria-live="polite"><span className="status-dot"/>{status}</div>
      <nav className="workspace-mode-nav" aria-label="Workspace mode">
        <button type="button" aria-pressed={activeWorkspace === "planner"} className={activeWorkspace === "planner" ? "active" : ""} onClick={() => setActiveWorkspace("planner")}><LayoutGrid size={14}/> Planner</button>
        <button type="button" aria-pressed={activeWorkspace === "photo"} className={activeWorkspace === "photo" ? "active" : ""} onClick={() => setActiveWorkspace("photo")}><ImagePlus size={14}/> Furniture editor</button>
      </nav>
      <div className="top-actions"><button className="icon-btn" title="Export layout" aria-label="Export room layout" onClick={downloadPlan}><Download size={17}/></button><button className="avatar" aria-label="Profile">RL</button></div>
    </header>
    <div className="workspace">
      <aside className="sidebar">
        <div className="section-label">YOUR PROJECT</div>
        <div className="project-card"><div className="project-thumb"><Box size={24}/></div><div><strong>Living room concept</strong><small>Draft · Updated just now</small></div><ChevronDown size={15}/></div>
        <div className="section-label controls-label">DESIGN INPUTS</div>
        <label className="field-label">Room type</label>
        <div className="select-wrap"><select value={roomType} onChange={e=>setRoomType(e.target.value)}>{["Living room","Bedroom","Dining room","Home office","Kitchen","Children's room"].map(x=><option key={x}>{x}</option>)}</select><ChevronDown size={15}/></div>
        <div className="dimensions-row">
          <label><span>Width (m)</span><input type="number" min=".8" max="15" step=".1" value={roomWidth} onChange={e=>setRoomWidth(Math.max(.8,Number(e.target.value)||.8))}/></label>
          <label><span>Depth (m)</span><input type="number" min=".8" max="15" step=".1" value={roomDepth} onChange={e=>setRoomDepth(Math.max(.8,Number(e.target.value)||.8))}/></label>
        </div>
        <label className="field-label">Design style</label>
        <div className="select-wrap"><select value={style} onChange={e=>setStyle(e.target.value)}>{styles.map(x=><option key={x}>{x}</option>)}</select><ChevronDown size={15}/></div>
        <label className="field-label">Design brief</label>
        <textarea className="prompt" rows={4} value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Describe your ideal room..."/>
        <div className="photo-editor-section">
        <div className="upload-box" onClick={()=>fileInput.current?.click()} role="button" aria-label="Upload a room photo" tabIndex={0} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();fileInput.current?.click();}}}>
          {photo?<img src={photo} alt="Uploaded room reference"/>:<><span className="upload-icon"><ImagePlus size={19}/></span><strong>Upload room photo</strong><small>JPG or PNG · optional reference</small></>}
          <input ref={fileInput} type="file" accept="image/png,image/jpeg,image/webp,application/pdf" hidden onChange={e=>upload(e.target.files?.[0])}/>
          {photo&&<button type="button" className="remove-photo" aria-label="Remove uploaded room photo" onClick={e=>{e.stopPropagation();setPhoto(null);setMaskImage(null);setRoomId(null);setResult(null)}}><X size={14}/></button>}
        </div>
        {photo&&<div className="mask-editor-section">
          <label className="field-label">Mark furniture to replace</label>
          <p className="privacy-note">Paint over only the furniture you want to change. White mask pixels are edited; the black area is preserved.</p>
          <ImageMaskEditor imageDataUrl={photo} onMaskChange={handleMaskChange}/>
          <div className="mask-status">{maskImage?"Edit mask ready":"Paint over the target furniture to create a mask"}</div>
        </div>}
        <div className="panel-card" style={{marginTop:14}}>
          <div className="panel-heading"><div><span className="eyebrow">SPATIAL EXPLORATION</span><h2>Explore room viewpoints</h2></div><Camera size={17}/></div>
          <p className="privacy-note">Uses your uploaded room photo and the isolated InSpatio worker. Results are exploratory, not a metrically accurate 3D reconstruction.</p>
          <label className="field-label" htmlFor="inspatio-input-source">Input image</label>
          <div className="select-wrap"><select id="inspatio-input-source" value={spatialInputSource} onChange={e=>setSpatialInputSource(e.target.value as "original"|"generated")} disabled={spatialBusy}>
            <option value="original">Original room photo</option>
            <option value="generated" disabled={!result}>Generated room image{result ? "" : " (generate an image first)"}</option>
          </select><ChevronDown size={15}/></div>
          <p className="privacy-note">{spatialInputSource === "generated" ? "InSpatio will use the current generated still image and store it separately from the original room photo." : "InSpatio will use the original uploaded room photo."}</p>
          <label className="field-label" htmlFor="inspatio-trajectory">Camera preset</label>
          <div className="select-wrap"><select id="inspatio-trajectory" value={spatialTrajectory} onChange={e=>setSpatialTrajectory(e.target.value as "orbit"|"zoom"|"static")}><option value="orbit">Orbit preview</option><option value="zoom">Zoom preview</option><option value="static">Static preview</option></select><ChevronDown size={15}/></div>
          <button className="generate-btn" onClick={exploreViewpoints} disabled={spatialBusy || !(spatialInputSource === "generated" ? result : photo)}><Camera size={16}/>{spatialBusy?"Generating viewpoints…":"Explore viewpoints"}<span className="local-pill">EXPERIMENTAL</span></button>
          {spatialBusy && spatialJob?.jobId && <button type="button" className="result-secondary-action" onClick={cancelSpatialPolling}>Stop waiting (job may continue)</button>}
          {!spatialBusy && spatialJob?.jobId && ["queued", "running"].includes(spatialJob?.state) && <button type="button" className="result-secondary-action" onClick={resumeViewpoints}>Resume status polling for job {spatialJob.jobId}</button>}
          {spatialJob&&<div className="notice">Job {spatialJob.jobId}: {spatialJob.state}{spatialJob.elapsedSeconds!=null?` · ${spatialJob.elapsedSeconds}s`:""}{spatialJob.logTail? <details><summary>Inference log</summary><pre style={{whiteSpace:"pre-wrap",maxHeight:180,overflow:"auto"}}>{spatialJob.logTail}</pre></details>:null}</div>}
          {spatialVideo&&<div style={{marginTop:12}}><video controls playsInline src={spatialVideo} style={{width:"100%",borderRadius:10}}/><a href={spatialVideo} target="_blank" rel="noreferrer">Open video in a new tab</a></div>}
        </div>
        <RoomStudioWorkflow apiBase={apiBase} apiToken={apiToken} onApiTokenChange={setApiToken} roomId={roomId} onRoomIdChange={setRoomId} sourceImage={photo} manualMaskImage={maskImage} roomType={roomType} selectedFurniture={selectedItem?.name || "furniture"} prompt={prompt} style={style} generatedResult={result} onGeneratedResult={setResult} />
        <button className="generate-btn" onClick={generate} disabled={busy}><WandSparkles size={17}/>{busy?`Generating… ${generationElapsedSeconds}s`:photo?"Replace marked furniture":"Generate design"}<span className="local-pill">LOCAL</span></button>
        <p className="privacy-note"><Check size={13}/> Images are generated by your local SwarmUI instance when connected.</p>
        {apiMessage&&<div className="notice" role="status" aria-live="polite">{apiMessage}</div>}
        <div className="sidebar-bottom"><span className="gpu-indicator"/><div><strong>GPU pipeline</strong><small>{apiBase?"Configured endpoint":"Not connected · demo mode"}</small></div><button className="tiny-icon" aria-label="Connection details" title="Connection details" onClick={()=>setApiMessage("Set VITE_API_BASE_URL in .env.local, start the local API and SwarmUI at http://127.0.0.1:7801. Upload a room photo and paint a mask over the furniture to replace it.")}>ⓘ</button></div>
        </div>
      </aside>
      <section className="main-panel">
        <div className="canvas-header"><div><div className="eyebrow">DESIGN WORKSPACE / LIVING ROOM</div><h1>Make space for better ideas.</h1><p>Shape your layout, explore it in 3D, then connect your local AI pipeline.</p></div><div className="view-switch"><button className={tab==="3d"?"active":""} onClick={()=>setTab("3d")}><Move3D size={15}/> 3D view</button><button className={tab==="plan"?"active":""} onClick={()=>setTab("plan")}><LayoutGrid size={15}/> Floor plan</button></div></div>
        <div className="canvas-card">
          {tab==="3d"?<Suspense fallback={<div>Loading 3D room...</div>}><ThreeRoom items={validItems} width={roomWidth} depth={roomDepth}/></Suspense>:<FloorPlan items={validItems} width={roomWidth} depth={roomDepth} selected={selected} onSelect={setSelected} onMove={updateItem}/>}
          <div className="canvas-badge"><span className="live-dot"/>{tab==="3d"?"INTERACTIVE 3D SCENE":"EDITABLE FLOOR PLAN"}</div>
          <div className="canvas-toolbar"><button type="button" onClick={()=>{setRoomWidth(5);setRoomDepth(4)}} aria-label="Reset room dimensions" title="Reset room dimensions"><RefreshCw size={15}/></button><span className="toolbar-divider"/><button type="button" onClick={downloadPlan} aria-label="Export room layout" title="Export layout"><Download size={15}/></button></div>
        </div>
        {activeWorkspace === "planner" && <GlbExperimentPanel items={validItems} width={roomWidth} depth={roomDepth} />}
        {activeWorkspace === "photo" && !result && <section className="photo-editor-empty panel-card" aria-labelledby="photo-empty-title">
          <span className="eyebrow">FURNITURE EDITOR</span>
          <h2 id="photo-empty-title">{photo ? (maskImage ? "Your mask is ready for review" : "Mark the furniture to replace") : "Start with a room photo"}</h2>
          <p>{photo ? (maskImage ? "Your source photo and mask are ready. Use the Replace marked furniture action in the sidebar when you are satisfied with the selected area." : "Paint over the specific furniture you want to replace. The black area is preserved.") : "Upload a JPG, PNG or WebP in the sidebar. Your source image remains unchanged while you review generated results."}</p>
          {photo && <img src={photo} alt="Current source room photo" />}
          <small>Current workspace: Furniture editor. Your room dimensions, layout, source image and preference state are preserved when switching workspaces.</small>
        </section>}
        {result&&<section className="result-review panel-card" ref={resultReviewRef} aria-labelledby="result-review-title" aria-live="polite">
          <div className="result-review-heading">
            <div>
              <span className="eyebrow">IMAGE RESULT</span>
              <h2 id="result-review-title">Review your furniture replacement</h2>
              <p>Compare the original room with the generated image. Select either image to inspect it at a larger size.</p>
            </div>
            <span className="result-review-status"><Check size={14}/> Result ready</span>
          </div>
          {photo && <section className="before-after-comparison" aria-label="Interactive before and after comparison">
            <div className="comparison-stage" style={{ "--comparison-position": `${comparisonPosition}%` } as React.CSSProperties}>
              <img className="comparison-result" src={result} alt="Generated furniture replacement" />
              <div className="comparison-before" style={{ clipPath: `inset(0 ${100 - comparisonPosition}% 0 0)` }}>
                <img src={photo} alt="" aria-hidden="true" />
              </div>
              <div className="comparison-divider" style={{ left: `${comparisonPosition}%` }} aria-hidden="true"><span /></div>
              <span className="comparison-tag comparison-tag-before">ORIGINAL</span>
              <span className="comparison-tag comparison-tag-after">GENERATED</span>
            </div>
            <label className="comparison-slider-control">
              <span>Drag to compare original and generated images</span>
              <input type="range" min="0" max="100" step="1" value={comparisonPosition} aria-valuetext={`${comparisonPosition}% original, ${100 - comparisonPosition}% generated`} onChange={event => setComparisonPosition(Number(event.target.value))} />
              <small>{comparisonPosition}% original · {100 - comparisonPosition}% generated</small>
            </label>
          </section>}
          <div className={"result-review-grid" + (photo ? "" : " result-review-grid-single")}>
            {photo&&<article className="result-review-image">
              <div className="result-image-heading">
                <div><span className="result-number">1</span><strong>Original room photo</strong></div>
                <span className="result-image-tag">BEFORE</span>
              </div>
              <button type="button" className="result-image-button" onClick={()=>setImagePreview({src:photo,title:"Original room photo"})} aria-label="Open original room photo at full size">
                <img src={photo} alt="Original room before furniture replacement"/>
                <span className="result-zoom-hint">Click to enlarge</span>
              </button>
              <p className="result-image-caption">Your source photo. It remains unchanged.</p>
              <button type="button" className="result-secondary-action" onClick={()=>setImagePreview({src:photo,title:"Original room photo"})}>View original full size</button>
            </article>}
            <article className="result-review-image result-review-image-output">
              <div className="result-image-heading">
                <div><span className="result-number">2</span><strong>Generated replacement</strong></div>
                <span className="result-image-tag result-image-tag-new">NEW RESULT</span>
              </div>
              <button type="button" className="result-image-button" onClick={()=>setImagePreview({src:result,title:"Generated replacement"})} aria-label="Open generated replacement at full size">
                <img src={result} alt="Generated room after furniture replacement"/>
                <span className="result-zoom-hint">Click to enlarge</span>
              </button>
              <p className="result-image-caption">Check the changed furniture, edges, shadows and anything outside the mask.</p>
              <div className="result-action-row">
                <button type="button" className="result-primary-action" onClick={()=>setImagePreview({src:result,title:"Generated replacement"})}>View result full size</button>
                <a className="result-download-action" href={result} download="roomstudio-replacement.png"><Download size={14}/> Download image</a>
              </div>
            </article>
          </div>
          <div className="result-review-guidance">
            <strong>What to inspect</strong>
            <p>Check whether the result looks plausible, the furniture borders are clean, and any unmasked areas remain consistent. Drag the comparison slider above, or inspect each image at full size.</p>
            <div className="result-review-next-actions">
              <button type="button" className="result-secondary-action" onClick={() => document.querySelector(".mask-editor-section")?.scrollIntoView({ behavior: "smooth", block: "center" })}>Revise mask</button>
              <button type="button" className="result-secondary-action" onClick={() => { const field = document.querySelector<HTMLTextAreaElement>(".prompt"); field?.scrollIntoView({ behavior: "smooth", block: "center" }); field?.focus(); }}>Revise design brief</button>
              <button type="button" className="result-secondary-action" onClick={() => document.querySelector(".workflow-panel")?.scrollIntoView({ behavior: "smooth", block: "center" })}>Try another product</button>
            </div>
            <small>Results from “Replace selected furniture and save version” are saved automatically. For images from the separate “Replace marked furniture” button, use “Save generated version” in the Room workflow if you want to keep them in the history.</small>
          </div>
        </section>}
        <div className="bottom-grid">
          <div className="panel-card furniture-panel"><div className="panel-heading"><div><span className="eyebrow">SCENE OBJECTS</span><h2>Furniture & decor</h2></div><span className="count">{items.length} items</span></div><div className="object-list">{items.map(item=><button key={item.id} className={`object-row ${selected===item.id?"selected":""}`} onClick={()=>setSelected(item.id)}><span className="object-swatch" style={{background:item.color}}/><span>{item.name}</span><span className="object-size">{item.w.toFixed(1)} × {item.d.toFixed(1)}m</span></button>)}</div><div className="add-row"><button onClick={()=>addItem("Chair")}><Plus size={14}/> Chair</button><button onClick={()=>addItem("Desk")}><Plus size={14}/> Desk</button><button onClick={()=>addItem("Bed")}><Plus size={14}/> Bed</button><button onClick={()=>addItem("Wardrobe")}><Plus size={14}/> Storage</button></div></div>
          <div className="panel-card properties-panel"><div className="panel-heading"><div><span className="eyebrow">OBJECT PROPERTIES</span><h2>{selectedItem?.name||"Select an object"}</h2></div><span className="property-icon"><Ruler size={16}/></span></div>{selectedItem?<><div className="property-grid"><label><span>Width (m)</span><input type="number" min=".2" step=".1" value={selectedItem.w} onChange={e=>updateItem(selectedItem.id,{w:Math.max(.2,Math.min(roomWidth,Number(e.target.value)||.2))})}/></label><label><span>Depth (m)</span><input type="number" min=".2" step=".1" value={selectedItem.d} onChange={e=>updateItem(selectedItem.id,{d:Math.max(.2,Math.min(roomDepth,Number(e.target.value)||.2))})}/></label><label><span>X position (m)</span><input type="number" min="0" step=".1" value={selectedItem.x} onChange={e=>updateItem(selectedItem.id,{x:Math.max(0,Number(e.target.value)||0)})}/></label><label><span>Z position (m)</span><input type="number" min="0" step=".1" value={selectedItem.z} onChange={e=>updateItem(selectedItem.id,{z:Math.max(0,Number(e.target.value)||0)})}/></label></div><div className="color-row"><span>Material tone</span><div>{colors.map(c=><button key={c} aria-label={`Set color ${c}`} className={`color-chip ${selectedItem.color===c?"chosen":""}`} style={{background:c}} onClick={()=>updateItem(selectedItem.id,{color:c})}/>)}</div></div><button className="remove-item" onClick={()=>{setItems(prev=>prev.filter(i=>i.id!==selectedItem.id));setSelected(items.find(i=>i.id!==selectedItem.id)?.id||"")}}><X size={14}/> Remove object</button></>:<p>Select an object from the list.</p>}</div>
        </div>
        <footer className="footer-note"><Sparkles size={14}/> Prototype workspace · Layout editing is live. AI generation requires a connected local backend.</footer>
      </section>
    </div>
    {imagePreview&&<div className="image-preview-overlay" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)setImagePreview(null);}}>
      <section className="image-preview-dialog" role="dialog" aria-modal="true" aria-label={imagePreview.title}>
        <header className="image-preview-header">
          <div><span className="eyebrow">IMAGE PREVIEW</span><h2>{imagePreview.title}</h2><p>Press Escape or use Close to return to RoomStudio.</p></div>
          <button ref={imagePreviewCloseRef} type="button" aria-label="Close enlarged image preview" className="image-preview-close" onClick={()=>setImagePreview(null)}><X size={18}/> Close</button>
        </header>
        <div className="image-preview-stage"><img src={imagePreview.src} alt={imagePreview.title}/></div>
      </section>
    </div>}
  </main>;
}

function FloorPlan({items,width,depth,selected,onSelect,onMove}:{items:Item[];width:number;depth:number;selected:string;onSelect:(id:string)=>void;onMove:(id:string,p:Partial<Item>)=>void}) {
  const [drag,setDrag]=useState<{id:string;startX:number;startY:number;itemX:number;itemZ:number}|null>(null);
  const scale=Math.min(700/width,430/depth);
  const pad=65, w=width*scale, h=depth*scale;
  return <div className="plan-wrap"><svg viewBox={`0 0 ${w+pad*2} ${h+pad*2}`} className="plan-svg" onPointerMove={e=>{if(!drag)return;const rect=e.currentTarget.getBoundingClientRect();const dx=(e.clientX-drag.startX)/rect.width*(w+pad*2)/scale;const dz=(e.clientY-drag.startY)/rect.height*(h+pad*2)/scale;onMove(drag.id,{x:Math.max(0,Math.min(width-(items.find(i=>i.id===drag.id)?.w||.1),drag.itemX+dx)),z:Math.max(0,Math.min(depth-(items.find(i=>i.id===drag.id)?.d||.1),drag.itemZ+dz))})}} onPointerUp={()=>setDrag(null)} onPointerLeave={()=>setDrag(null)}>
    <defs><pattern id="plan-grid" width={scale/2} height={scale/2} patternUnits="userSpaceOnUse"><path d={`M ${scale/2} 0 L 0 0 0 ${scale/2}`} fill="none" stroke="#e6e1d7" strokeWidth=".6"/></pattern></defs>
    <rect x={pad} y={pad} width={w} height={h} fill="url(#plan-grid)" stroke="#4c514a" strokeWidth="5"/>
    <text x={pad+w/2} y={pad-28} textAnchor="middle" fontSize="12" fill="#77786f">{width.toFixed(1)} m</text>
    <text x={pad-28} y={pad+h/2} textAnchor="middle" fontSize="12" fill="#77786f" transform={`rotate(-90 ${pad-28} ${pad+h/2})`}>{depth.toFixed(1)} m</text>
    {items.map(item=><g key={item.id} transform={`translate(${pad+item.x*scale},${pad+item.z*scale})`} onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);onSelect(item.id);setDrag({id:item.id,startX:e.clientX,startY:e.clientY,itemX:item.x,itemZ:item.z})}} style={{cursor:"grab"}}><rect width={item.w*scale} height={item.d*scale} rx="7" fill={item.color} fillOpacity=".88" stroke={selected===item.id?"#35483a":"#fff"} strokeWidth={selected===item.id?3:1.5}/><text x={item.w*scale/2} y={item.d*scale/2+4} textAnchor="middle" fontSize={Math.min(12,Math.max(8,item.w*scale/8))} fill="#fff" fontWeight="600" pointerEvents="none">{item.name}</text>{selected===item.id&&<rect x="-3" y="-3" width={item.w*scale+6} height={item.d*scale+6} rx="8" fill="none" stroke="#35483a" strokeDasharray="4 4" strokeWidth="1.5" pointerEvents="none"/>}</g>)}
  </svg><div className="plan-instructions"><Move3D size={14}/> Select and drag furniture to move it. Set exact coordinates in Object Properties.</div></div>;
}
