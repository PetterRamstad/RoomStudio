import { FormEvent, useCallback, useEffect, useState } from "react";
import { Bot, Check, Database, ScanSearch, Sparkles, Tag } from "lucide-react";

type Product = {
  id: string;
  name: string;
  category: string;
  source: string;
  styleTags: string[];
  colorMaterial: string[];
  price: number | null;
  dimensionsVerified: boolean;
  score?: number;
  matchReasons?: string[];
};

type Detection = {
  candidateId: string;
  label: string;
  confidence: number;
  box: { x1: number; y1: number; x2: number; y2: number };
  imageWidth: number;
  imageHeight: number;
};

type WorkflowRun = {
  id: string;
  status: string;
  approvalRequired: boolean;
  events: Array<{ tool: string; status: string; evidence?: Record<string, unknown> }>;
};

type Props = {
  apiBase: string;
  roomId: string | null;
  onRoomIdChange: (id: string | null) => void;
  sourceImage: string | null;
  roomType: string;
  selectedFurniture: string;
  prompt: string;
  style: string;
  generatedResult: string | null;
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (HTTP ${response.status}).`);
  }
  return body as T;
}

export default function RoomStudioWorkflow({
  apiBase, roomId, onRoomIdChange, sourceImage, roomType, selectedFurniture,
  prompt, style, generatedResult,
}: Props) {
  const [products, setProducts] = useState<Product[]>([]);
  const [recommendations, setRecommendations] = useState<Product[]>([]);
  const [productId, setProductId] = useState("");
  const [newId, setNewId] = useState("catalog-sofa-1");
  const [newName, setNewName] = useState("Beige linen sofa");
  const [newCategory, setNewCategory] = useState("sofa");
  const [newStyle, setNewStyle] = useState("Scandinavian");
  const [newMaterial, setNewMaterial] = useState("beige, linen, oak");
  const [newSource, setNewSource] = useState("Manually curated");
  const [detections, setDetections] = useState<Detection[]>([]);
  const [selectedDetection, setSelectedDetection] = useState<Detection | null>(null);
  const [maskUrl, setMaskUrl] = useState("");
  const [workflow, setWorkflow] = useState<WorkflowRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const api = useCallback((path: string) => `${apiBase.replace(/\/$/, "")}${path}`, [apiBase]);

  const loadCatalog = useCallback(async () => {
    if (!apiBase) return;
    try {
      const result = await requestJson<{ products: Product[] }>(api("/api/catalog/products?limit=200"));
      setProducts(result.products);
      const ranked = await requestJson<{ products: Product[] }>(api("/api/catalog/recommendations?profileId=local"));
      setRecommendations(ranked.products);
      setProductId((current) => current && result.products.some((product) => product.id === current)
        ? current : result.products[0]?.id || "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load the furniture catalog.");
    }
  }, [api, apiBase]);

  useEffect(() => { void loadCatalog(); }, [loadCatalog]);

  async function saveRoom() {
    if (!sourceImage || !apiBase) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const room = await requestJson<{ id: string }>(api("/api/rooms"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sourceImage, roomType }),
      });
      onRoomIdChange(room.id);
      setMessage("Room image saved as a persistent local project.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the room.");
    } finally { setBusy(false); }
  }

  async function addProduct(event: FormEvent) {
    event.preventDefault();
    if (!apiBase) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const created = await requestJson<Product>(api("/api/catalog/products"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: newId.trim(), name: newName.trim(), category: newCategory.trim().toLowerCase(),
          source: newSource.trim(), styleTags: newStyle.split(",").map((x) => x.trim()).filter(Boolean),
          colorMaterial: newMaterial.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
          dimensions: {}, dimensionsVerified: false,
        }),
      });
      setProductId(created.id);
      setMessage("Catalog product added. Product dimensions remain unspecified until verified.");
      await loadCatalog();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add the product.");
    } finally { setBusy(false); }
  }

  async function detectFurniture() {
    if (!apiBase || !roomId) return;
    setBusy(true); setError(""); setMessage(""); setDetections([]); setSelectedDetection(null); setMaskUrl("");
    try {
      const result = await requestJson<{ candidates: Detection[]; message: string }>(api("/api/vision/detect"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ roomId, prompt: `${selectedFurniture.toLowerCase()} .` }),
      });
      setDetections(result.candidates);
      setMessage(result.candidates.length ? result.message : "No matching furniture was detected. Refine the prompt or use manual masking.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Furniture detection failed.");
    } finally { setBusy(false); }
  }

  async function segmentFurniture(detection: Detection) {
    if (!apiBase || !roomId) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await requestJson<{ maskUrl: string; confidence: number; areaRatio: number }>(api("/api/vision/segment"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ roomId, box: [detection.box.x1, detection.box.y1, detection.box.x2, detection.box.y2] }),
      });
      setSelectedDetection(detection);
      setMaskUrl(api(result.maskUrl));
      setMessage(`Segmentation created (confidence ${result.confidence.toFixed(2)}). Review the mask before replacement.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Segmentation failed.");
    } finally { setBusy(false); }
  }

  async function submitPreference() {
    if (!apiBase || !productId) return;
    const shown = products.slice(0, 5).map((item) => item.id);
    if (!shown.includes(productId)) {
      setError("Choose one of the first five catalog products shown in this round.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      await requestJson(api(`/api/preferences/local/feedback`), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shownProductIds: shown, chosenProductId: productId }),
      });
      await loadCatalog();
      setMessage("Preference recorded. The recommendation ranking has been updated.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save feedback.");
    } finally { setBusy(false); }
  }

  async function createWorkflow() {
    if (!apiBase || !roomId || !productId) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await requestJson<WorkflowRun>(api("/api/agent/workflows"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ roomId, targetFurniture: selectedFurniture, productId, prompt }),
      });
      setWorkflow(result);
      setMessage("The agent prepared a plan. No generation starts before you approve it.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create the plan.");
    } finally { setBusy(false); }
  }

  async function approveWorkflow() {
    if (!apiBase || !workflow) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await requestJson<WorkflowRun>(api(`/api/agent/workflows/${workflow.id}/approve`), { method: "POST" });
      setWorkflow(result);
      setMessage("Plan approved. This only records approval; use the explicit replacement action to run generation.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not approve the plan.");
    } finally { setBusy(false); }
  }

  async function saveGeneratedVersion() {
    if (!apiBase || !roomId || !generatedResult) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const room = await requestJson<{ sourceAsset?: { id: string } }>(api(`/api/rooms/${roomId}`));
      await requestJson(api(`/api/rooms/${roomId}/design-versions`), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          outputImage: generatedResult, prompt, sourceAssetId: room.sourceAsset?.id,
          productId: productId || undefined, settings: { style, roomType },
        }),
      });
      setMessage("Generated image saved as a new design version. The source image remains unchanged.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save design version.");
    } finally { setBusy(false); }
  }

  return <section className="workflow-panel">
    <div className="wf-title"><Database size={16}/><div><strong>Room workflow</strong><small>Persistence · vision · catalog · preferences · agent</small></div></div>
    {!apiBase && <p className="wf-hint">Set VITE_API_BASE_URL and start the local API to use the project workflow.</p>}
    <div className="wf-step">
      <div className="wf-step-title">1. Save room project</div>
      <p>{roomId ? `Saved room ID: ${roomId}` : "Save the uploaded photograph and metadata to the local project store."}</p>
      <button type="button" disabled={!apiBase || !sourceImage || Boolean(roomId) || busy} onClick={saveRoom}>
        <Database size={14}/>{roomId ? "Room saved" : "Save room locally"}
      </button>
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><ScanSearch size={14}/> 2. Detect and segment furniture</div>
      <p>Uses configured Grounding DINO and SAM2 assets. Proposed masks require user review.</p>
      <button type="button" disabled={!apiBase || !roomId || !sourceImage || busy} onClick={detectFurniture}>
        <ScanSearch size={14}/>{busy ? "Working…" : `Detect ${selectedFurniture.toLowerCase()}`}
      </button>
      {detections.map((item) => <div className="wf-detection" key={item.candidateId}>
        <span>{item.label} · {(item.confidence * 100).toFixed(0)}%</span>
        <button type="button" disabled={busy} onClick={() => void segmentFurniture(item)}>Segment</button>
      </div>)}
      {maskUrl && <div className="wf-mask"><img src={maskUrl} alt="Proposed binary furniture mask"/><span>Review this mask before using it. Manual masking remains available above.</span></div>}
      {selectedDetection && <small>Selected box: {Math.round(selectedDetection.box.x1)}, {Math.round(selectedDetection.box.y1)} to {Math.round(selectedDetection.box.x2)}, {Math.round(selectedDetection.box.y2)}</small>}
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Tag size={14}/> 3. Furniture catalog</div>
      <label>Product to use<select value={productId} onChange={(event) => setProductId(event.target.value)}>
        <option value="">Select a catalog product</option>
        {products.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.category})</option>)}
      </select></label>
      {products.slice(0, 5).map((item) => <div className="wf-product" key={item.id}>
        <button type="button" className={productId === item.id ? "wf-selected" : ""} onClick={() => setProductId(item.id)}>{item.name}</button>
        <small>{item.styleTags.join(", ") || "No style tags"} · {item.dimensionsVerified ? "dimensions verified" : "dimensions unverified"}</small>
      </div>)}
      <form className="wf-add-product" onSubmit={addProduct}>
        <strong>Add a sourced catalog item</strong>
        <input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="Unique product ID" required/>
        <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Product name" required/>
        <div className="wf-two-fields">
          <input value={newCategory} onChange={(e) => setNewCategory(e.target.value)} placeholder="Category" required/>
          <input value={newSource} onChange={(e) => setNewSource(e.target.value)} placeholder="Source" required/>
        </div>
        <input value={newStyle} onChange={(e) => setNewStyle(e.target.value)} placeholder="Style tags, comma separated"/>
        <input value={newMaterial} onChange={(e) => setNewMaterial(e.target.value)} placeholder="Colors/materials, comma separated"/>
        <button type="submit" disabled={!apiBase || busy}>Add product</button>
      </form>
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Sparkles size={14}/> 4. Preference feedback</div>
      <p>Choose a product from the current first-five comparison round to update the transparent preference vector.</p>
      <button type="button" disabled={!apiBase || !productId || products.length < 2 || busy} onClick={submitPreference}>I prefer selected item</button>
      {recommendations.slice(0, 3).map((item) => <div className="wf-recommendation" key={item.id}>
        <span>{item.name}</span><small>Score {item.score ?? 0}{item.matchReasons?.length ? ` · ${item.matchReasons.join("; ")}` : ""}</small>
      </div>)}
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Bot size={14}/> 5. Design agent plan</div>
      <p>The bounded agent uses registered tools and records a plan. Approval does not itself start GPU work.</p>
      <button type="button" disabled={!apiBase || !roomId || !productId || busy} onClick={createWorkflow}>Prepare replacement plan</button>
      {workflow && <div className="wf-agent-run">
        <strong>Plan status: {workflow.status}</strong>
        {workflow.events.map((event, index) => <small key={`${event.tool}-${index}`}>{event.tool}: {event.status}</small>)}
        {workflow.status === "awaiting_approval" && <button type="button" disabled={busy} onClick={approveWorkflow}><Check size={14}/> Approve plan</button>}
      </div>}
    </div>

    {generatedResult && roomId && <div className="wf-step">
      <div className="wf-step-title">6. Save design version</div>
      <p>Store this generated result alongside the room, selected product and prompt.</p>
      <button type="button" disabled={busy} onClick={saveGeneratedVersion}>Save generated version</button>
    </div>}
    {message && <div className="wf-message">{message}</div>}
    {error && <div className="wf-error" role="alert">{error}</div>}
  </section>;
}
