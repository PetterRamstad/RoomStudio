import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Bot, Check, Database, ScanSearch, Sparkles, Tag } from "lucide-react";
import { requestBlob, requestJson as sharedRequestJson } from "./api/client";

type Product = {
  id: string;
  name: string;
  category: string;
  source: string;
  productUrl: string | null;
  imageUrl: string | null;
  attribution: string | null;
  dimensions: { widthMm: number | null; heightMm: number | null; depthMm: number | null };
  dimensionsVerified: boolean;
  styleTags: string[];
  colorMaterial: string[];
  price: number | null;
  score?: number;
  matchReasons?: string[];
};

type Detection = {
  candidateId: string;
  objectId?: string;
  label: string;
  confidence: number;
  box: { x1: number; y1: number; x2: number; y2: number };
  imageWidth: number;
  imageHeight: number;
};

type RoomObject = {
  id: string;
  label: string;
  category: string;
  confidence: number | null;
  bbox: { x1: number; y1: number; x2: number; y2: number };
  maskAssetId: string | null;
  cutoutAssetId: string | null;
  attributes: Record<string, unknown>;
};

type DesignVersion = {
  id: string;
  roomId: string;
  sourceAssetId: string | null;
  outputAssetId: string | null;
  productId: string | null;
  prompt: string;
  settings: Record<string, unknown>;
  createdAt: string;
};

type WorkflowRun = {
  id: string;
  status: string;
  approvalRequired: boolean;
  events: Array<{ tool: string; status: string; evidence?: Record<string, unknown> }>;
};

type DependencyStatus = {
  localApi?: { state: string };
  swarmui?: { state: string; statusCode?: number; message?: string };
  vision?: { state: string; message?: string };
  inspatio?: { state: string; ready?: boolean; queueDepth?: number; message?: string };
  checkedAt?: string;
  note?: string;
};

type Props = {
  apiBase: string;
  apiToken: string;
  onApiTokenChange: (token: string) => void;
  roomId: string | null;
  onRoomIdChange: (id: string | null) => void;
  sourceImage: string | null;
  manualMaskImage: string | null;
  roomType: string;
  selectedFurniture: string;
  prompt: string;
  style: string;
  generatedResult: string | null;
  onGeneratedResult: (imageDataUrl: string) => void;
};

async function requestJsonRaw<T>(url: string, init?: RequestInit, apiToken = ""): Promise<T> {
  return sharedRequestJson<T>(url, init, apiToken);
}

export default function RoomStudioWorkflow({
  apiBase,
  apiToken,
  onApiTokenChange,
  roomId,
  onRoomIdChange,
  sourceImage,
  manualMaskImage,
  roomType,
  selectedFurniture,
  prompt,
  style,
  generatedResult,
  onGeneratedResult,
}: Props) {
  const [products, setProducts] = useState<Product[]>([]);
  const [recommendations, setRecommendations] = useState<Product[]>([]);
  const [productId, setProductId] = useState("");
  const [feedbackChoiceId, setFeedbackChoiceId] = useState("");
  const [preferenceFeedbackType, setPreferenceFeedbackType] = useState<"choose" | "dislike" | "not_interested">("choose");
  const [preferenceVersion, setPreferenceVersion] = useState(0);
  const [newId, setNewId] = useState("catalog-sofa-1");
  const [newName, setNewName] = useState("Beige linen sofa");
  const [newCategory, setNewCategory] = useState("sofa");
  const [newStyle, setNewStyle] = useState("Scandinavian");
  const [newMaterial, setNewMaterial] = useState("beige, linen, oak");
  const [newSource, setNewSource] = useState("");
  const [newProductUrl, setNewProductUrl] = useState("");
  const [newImageUrl, setNewImageUrl] = useState("");
  const [newAttribution, setNewAttribution] = useState("");
  const [newWidthMm, setNewWidthMm] = useState("");
  const [newHeightMm, setNewHeightMm] = useState("");
  const [newDepthMm, setNewDepthMm] = useState("");
  const [newDimensionsVerified, setNewDimensionsVerified] = useState(false);
  const [detections, setDetections] = useState<Detection[]>([]);
  const [roomObjects, setRoomObjects] = useState<RoomObject[]>([]);
  const [detectionScope, setDetectionScope] = useState<"all" | "selected">("all");
  const [selectedDetection, setSelectedDetection] = useState<Detection | null>(null);
  const [maskAssetId, setMaskAssetId] = useState("");
  const [maskUrl, setMaskUrl] = useState("");
  const [workflow, setWorkflow] = useState<WorkflowRun | null>(null);
  const [designVersions, setDesignVersions] = useState<DesignVersion[]>([]);
  const [historicalPreview, setHistoricalPreview] = useState<string | null>(null);
  const [historicalPreviewVersionId, setHistoricalPreviewVersionId] = useState<string | null>(null);
  const [persistedResultUrl, setPersistedResultUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dependencyStatus, setDependencyStatus] = useState<DependencyStatus | null>(null);
  const [dependencyError, setDependencyError] = useState("");
  const [checkingDependencies, setCheckingDependencies] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const api = useCallback((path: string) => apiBase.replace(/\/$/, "") + path, [apiBase]);
  const apiTokenRef = useRef(apiToken);
  apiTokenRef.current = apiToken;
  const requestJson = useCallback(
    <T,>(url: string, init?: RequestInit) => requestJsonRaw<T>(url, init, apiTokenRef.current),
    [],
  );
  const fetchAssetObjectUrl = useCallback(async (path: string) => {
    const blob = await requestBlob(api(path), apiToken);
    return URL.createObjectURL(blob);
  }, [api, apiToken]);
  const comparisonProducts = (recommendations.length ? recommendations : products).slice(0, 5);

  const loadDesignVersions = useCallback(async () => {
    if (!apiBase || !roomId) {
      setDesignVersions([]);
      return;
    }
    try {
      const result = await requestJson<{ versions: DesignVersion[] }>(
        api("/api/rooms/" + roomId + "/design-versions")
      );
      setDesignVersions(result.versions);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load design version history.");
    }
  }, [api, apiBase, roomId]);

  const loadRoomObjects = useCallback(async () => {
    if (!apiBase || !roomId) {
      setRoomObjects([]);
      return;
    }
    try {
      const result = await requestJson<{ objects: RoomObject[] }>(
        api("/api/rooms/" + roomId + "/objects?limit=500")
      );
      setRoomObjects(result.objects);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load saved room objects.");
    }
  }, [api, apiBase, roomId, requestJson]);

  const refreshDependencies = useCallback(async () => {
    if (!apiBase) return;
    setCheckingDependencies(true);
    setDependencyError("");
    try {
      const result = await requestJson<DependencyStatus>(api("/api/dependencies/status"));
      setDependencyStatus(result);
    } catch (caught) {
      setDependencyError(caught instanceof Error ? caught.message : "Dependency diagnostic request failed.");
    } finally {
      setCheckingDependencies(false);
    }
  }, [api, apiBase]);

  const loadCatalog = useCallback(async () => {
    if (!apiBase) return;
    try {
      const catalog = await requestJson<{ products: Product[] }>(api("/api/catalog/products?limit=200"));
      const ranking = await requestJson<{ products: Product[]; profile: { version: number } }>(
        api("/api/catalog/recommendations?profileId=local")
      );
      setProducts(catalog.products);
      setRecommendations(ranking.products);
      setPreferenceVersion(ranking.profile.version || 0);
      setProductId((current) =>
        current && catalog.products.some((product) => product.id === current)
          ? current
          : ranking.products[0]?.id || catalog.products[0]?.id || ""
      );
      const shown = ranking.products.slice(0, 5);
      setFeedbackChoiceId((current) => current && shown.some((product) => product.id === current)
        ? current
        : shown[0]?.id || "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load the furniture catalog.");
    }
  }, [api, apiBase]);

  useEffect(() => { void loadCatalog(); }, [loadCatalog]);
  useEffect(() => { void refreshDependencies(); }, [refreshDependencies]);
  useEffect(() => { void loadDesignVersions(); }, [loadDesignVersions]);
  useEffect(() => { void loadRoomObjects(); }, [loadRoomObjects]);
  useEffect(() => () => {
    if (maskUrl?.startsWith("blob:")) URL.revokeObjectURL(maskUrl);
  }, [maskUrl]);
  useEffect(() => () => {
    if (historicalPreview?.startsWith("blob:")) URL.revokeObjectURL(historicalPreview);
  }, [historicalPreview]);
  useEffect(() => {
    setMaskAssetId("");
    setMaskUrl("");
    setSelectedDetection(null);
    setDetections([]);
    setRoomObjects([]);
    setWorkflow(null);
  }, [roomId, sourceImage]);

  async function saveRoom() {
    if (!sourceImage || !apiBase) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const room = await requestJson<{ id: string }>(api("/api/rooms"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sourceImage, roomType }),
      });
      onRoomIdChange(room.id);
      setMaskAssetId("");
      setMaskUrl("");
      setMessage("Room photograph and metadata saved to local persistent storage.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the room.");
    } finally {
      setBusy(false);
    }
  }

  async function saveManualMask() {
    if (!apiBase || !roomId || !manualMaskImage) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<{ maskAsset: { id: string }; maskUrl: string }>(
        api("/api/rooms/" + roomId + "/masks"),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ maskImage: manualMaskImage }),
        }
      );
      setMaskAssetId(result.maskAsset.id);
      setMaskUrl(manualMaskImage);
      setSelectedDetection(null);
      setMessage("Manual mask saved as a room asset. Review it before generating the replacement.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the manual mask.");
    } finally {
      setBusy(false);
    }
  }

  async function addProduct(event: FormEvent) {
    event.preventDefault();
    if (!apiBase) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const dimensions: Record<string, number> = {};
      if (newWidthMm.trim()) dimensions.widthMm = Number(newWidthMm);
      if (newHeightMm.trim()) dimensions.heightMm = Number(newHeightMm);
      if (newDepthMm.trim()) dimensions.depthMm = Number(newDepthMm);
      if (newDimensionsVerified && Object.keys(dimensions).length !== 3) {
        throw new Error("Enter width, height and depth before marking dimensions verified.");
      }
      const created = await requestJson<Product>(api("/api/catalog/products"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: newId.trim(),
          name: newName.trim(),
          category: newCategory.trim().toLowerCase(),
          source: newSource.trim(),
          productUrl: newProductUrl.trim() || undefined,
          imageUrl: newImageUrl.trim() || undefined,
          attribution: newAttribution.trim() || undefined,
          styleTags: newStyle.split(",").map((x) => x.trim()).filter(Boolean),
          colorMaterial: newMaterial.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
          dimensions,
          dimensionsVerified: newDimensionsVerified,
        }),
      });
      setProductId(created.id);
      setMessage("Catalog item added with source metadata. Dimensions are only treated as verified when you explicitly mark them.");
      await loadCatalog();
      setProductId(created.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add the product.");
    } finally {
      setBusy(false);
    }
  }

  async function detectFurniture() {
    if (!apiBase || !roomId) return;
    setBusy(true);
    setError("");
    setMessage("");
    setDetections([]);
    setSelectedDetection(null);
    setMaskAssetId("");
    setMaskUrl("");
    try {
      const result = await requestJson<{ candidates: Detection[]; objects: RoomObject[]; message: string }>(api("/api/vision/detect"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ roomId, prompt: detectionScope === "all" ? "sofa . armchair . chair . dining chair . coffee table . side table . dining table . desk . bed . nightstand . dresser . wardrobe . cabinet . bookshelf . shelf . tv stand . ottoman . bench . floor lamp . table lamp . rug . plant ." : selectedFurniture.toLowerCase() + " ." }),
      });
      setDetections(result.candidates);
      setRoomObjects(result.objects || []);
      setMessage(result.candidates.length
        ? result.message
        : "No furniture matched this prompt. Refine the prompt or use the manual mask editor.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Furniture detection failed.");
    } finally {
      setBusy(false);
    }
  }

  async function segmentFurniture(detection: Detection) {
    if (!apiBase || !roomId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<{
        maskAsset: { id: string };
        maskUrl: string;
        confidence: number;
        areaRatio: number;
        object: RoomObject | null;
      }>(api("/api/vision/segment"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          roomId,
          objectId: detection.objectId || detection.candidateId,
          label: detection.label,
          box: [detection.box.x1, detection.box.y1, detection.box.x2, detection.box.y2],
        }),
      });
      const previewUrl = await fetchAssetObjectUrl(result.maskUrl);
      setSelectedDetection(detection);
      setMaskAssetId(result.maskAsset.id);
      setMaskUrl(previewUrl);
      if (result.object) {
        setRoomObjects((current) => [
          ...current.filter((item) => item.id !== result.object?.id),
          result.object as RoomObject,
        ]);
      }
      setMessage("Segmentation created and saved to the room object (match score " + result.confidence.toFixed(2) +
        "). Check the mask preview. It is not used until you click a replacement action.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Segmentation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function submitPreference() {
    if (!apiBase || !feedbackChoiceId) return;
    const shownProductIds = comparisonProducts.map((item) => item.id);
    if (!shownProductIds.includes(feedbackChoiceId)) {
      setError("Select an item from the current comparison round first.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await requestJson(api("/api/preferences/local/feedback"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shownProductIds, chosenProductId: feedbackChoiceId, feedbackType: preferenceFeedbackType }),
      });
      await loadCatalog();
      setMessage(preferenceFeedbackType === "choose"
        ? "Preference saved. The next comparison round uses this positive signal."
        : preferenceFeedbackType === "dislike"
        ? "Dislike saved. Similar styles and materials will be ranked lower in future rounds."
        : "Not interested saved. Future recommendations will avoid leaning toward these features.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save feedback.");
    } finally {
      setBusy(false);
    }
  }

  async function replaceSelectedFurniture() {
    if (!apiBase || !roomId || !maskAssetId || !productId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<{
        imageDataUrl: string;
        message: string;
        designVersion: { id: string };
      }>(api("/api/rooms/" + roomId + "/replace"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          maskAssetId,
          productId,
          prompt,
          style,
          roomType,
          targetFurniture: selectedFurniture,
          dimensions: {},
        }),
      });
      onGeneratedResult(result.imageDataUrl);
      setHistoricalPreview(null);
      setHistoricalPreviewVersionId(null);
      setPersistedResultUrl(result.imageDataUrl);
      await loadDesignVersions();
      setMessage("Replacement saved. Compare the original and generated images in the “Review your furniture replacement” panel in the main workspace.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Furniture replacement failed.");
    } finally {
      setBusy(false);
    }
  }

  async function createWorkflow() {
    if (!apiBase || !roomId || !productId || !maskAssetId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<WorkflowRun>(api("/api/agent/workflows"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          roomId,
          targetFurniture: selectedFurniture,
          productId,
          maskAssetId,
          prompt,
        }),
      });
      setWorkflow(result);
      setMessage("The bounded design workflow has prepared a plan. No generation starts before approval.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create the design plan.");
    } finally {
      setBusy(false);
    }
  }

  async function approveWorkflow() {
    if (!apiBase || !workflow) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<WorkflowRun>(api("/api/agent/workflows/" + workflow.id + "/approve"), {
        method: "POST",
      });
      setWorkflow(result);
      setMessage("Plan approved. Execution remains a separate explicit action.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not approve the plan.");
    } finally {
      setBusy(false);
    }
  }

  async function executeWorkflow() {
    if (!apiBase || !workflow || workflow.status !== "approved") return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await requestJson<{ workflow: WorkflowRun; result: { imageDataUrl: string } }>(
        api("/api/agent/workflows/" + workflow.id + "/execute"),
        { method: "POST" }
      );
      setWorkflow(result.workflow);
      onGeneratedResult(result.result.imageDataUrl);
      setHistoricalPreview(null);
      setHistoricalPreviewVersionId(null);
      setPersistedResultUrl(result.result.imageDataUrl);
      await loadDesignVersions();
      setMessage("Agent replacement saved. Compare the original and generated images in the main workspace review panel.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Agent workflow execution failed.");
    } finally {
      setBusy(false);
    }
  }

  async function previewSavedVersion(version: DesignVersion) {
    if (!apiBase || !roomId || !version.outputAssetId) return;
    setBusy(true);
    setError("");
    try {
      const previewUrl = await fetchAssetObjectUrl(
        "/api/rooms/" + roomId + "/assets/" + version.outputAssetId
      );
      setHistoricalPreview(previewUrl);
      setHistoricalPreviewVersionId(version.id);
      setMessage("Previewing saved version " + version.id + ". This does not replace or modify the current result.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load saved design version.");
    } finally {
      setBusy(false);
    }
  }

  async function saveGeneratedVersion() {
    if (!apiBase || !roomId || !generatedResult) return;
    if (generatedResult === persistedResultUrl) {
      setMessage("This result has already been saved as a design version.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const room = await requestJson<{ sourceAsset?: { id: string } }>(api("/api/rooms/" + roomId));
      await requestJson(api("/api/rooms/" + roomId + "/design-versions"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          outputImage: generatedResult,
          prompt,
          sourceAssetId: room.sourceAsset?.id,
          productId: productId || undefined,
          settings: { style, roomType },
        }),
      });
      setPersistedResultUrl(generatedResult);
      await loadDesignVersions();
      setMessage("Generated result saved as a version. The original source remains unchanged.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the design version.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="workflow-panel">
    <div className="wf-title">
      <Database size={16}/>
      <div><strong>Room workflow</strong><small>Persistence · vision · catalog · preferences · agent</small></div>
    </div>
    {!apiBase && <p className="wf-hint">Set VITE_API_BASE_URL and start the local API to use project persistence and model tools.</p>}
    <div className="wf-step wf-api-token">
      <label>Private API bearer token (optional)
        <input
          type="password"
          autoComplete="off"
          value={apiToken}
          onChange={(event) => onApiTokenChange(event.target.value)}
          placeholder="Enter token only if ROOMSTUDIO_API_TOKEN is configured"
        />
      </label>
      <small>Kept only in this browser session. Do not put a server secret in VITE_API_TOKEN or another public build-time variable.</small>
    </div>
    <div className="wf-step wf-dependency-status">
      <div className="wf-step-title">Service diagnostics</div>
      <button type="button" disabled={!apiBase || checkingDependencies} onClick={() => void refreshDependencies()}>
        {checkingDependencies ? "Checking services…" : "Refresh service status"}
      </button>
      {dependencyStatus && <>
        <div className="wf-service-row"><span>Local API</span><strong>{dependencyStatus.localApi?.state || "unknown"}</strong></div>
        <div className="wf-service-row"><span>SwarmUI endpoint</span><strong>{dependencyStatus.swarmui?.state || "unknown"}</strong></div>
        <div className="wf-service-row"><span>DINO / SAM2</span><strong>{dependencyStatus.vision?.state === "ready_for_smoke_test" ? "configured, smoke test needed" : "needs configuration"}</strong></div>
        <div className="wf-service-row"><span>InSpatio</span><strong>{dependencyStatus.inspatio?.ready ? "configured, smoke test needed" : (dependencyStatus.inspatio?.state || "unknown")}</strong></div>
        <small>{dependencyStatus.note || "Readiness and reachability checks are not inference quality tests."}</small>
      </>}
      {dependencyError && <div className="wf-error" role="alert">{dependencyError}</div>}
    </div>

    <div className="wf-step">
      <div className="wf-step-title">1. Save room project</div>
      <p>{roomId ? "Saved room ID: " + roomId : "Save the uploaded photograph and metadata to local persistent storage."}</p>
      <button type="button" disabled={!apiBase || !sourceImage || Boolean(roomId) || busy} onClick={saveRoom}>
        <Database size={14}/>{roomId ? "Room saved" : "Save room locally"}
      </button>
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><ScanSearch size={14}/> 2. Detect and segment furniture</div>
      <p>Uses Meta DINOv3 ViT-L/16 with dino.txt for open-vocabulary furniture proposals and masks. Review candidates and refine the proposed mask before replacing anything.</p>
      <label>Detection scope
        <select value={detectionScope} onChange={(event) => {
          setDetectionScope(event.target.value as "all" | "selected");
          setDetections([]); setSelectedDetection(null); setMaskAssetId(""); setMaskUrl("");
        }} disabled={busy}>
          <option value="all">All furniture categories</option>
          <option value="selected">Selected planner item only ({selectedFurniture})</option>
        </select>
      </label>
      <button type="button" disabled={!apiBase || !roomId || !sourceImage || busy} onClick={detectFurniture}>
        <ScanSearch size={14}/>{busy ? "Working…" : detectionScope === "all" ? "Detect all furniture" : "Detect " + selectedFurniture.toLowerCase()}
      </button>
      {detections.length > 0 && <small>{detections.length} candidate{detections.length === 1 ? "" : "s"} found. Select a box to inspect it, then segment only the object you intend to replace.</small>}
      {sourceImage && detections.length > 0 && <div style={{ position: "relative", width: "100%", lineHeight: 0, margin: "12px 0", borderRadius: 8, overflow: "hidden" }}>
        <img src={sourceImage} alt="Room photo with detected furniture bounding boxes" style={{ display: "block", width: "100%", height: "auto" }} />
        {detections.map((item) => {
          const width = Math.max(1, item.imageWidth);
          const height = Math.max(1, item.imageHeight);
          const active = selectedDetection?.candidateId === item.candidateId;
          return <button
            key={item.candidateId}
            type="button"
            aria-label={`Select ${item.label}, similarity score ${Math.round(item.confidence * 100)} percent`}
            aria-pressed={active}
            title={`${item.label} · match score ${Math.round(item.confidence * 100)}%`}
            onClick={() => setSelectedDetection(item)}
            disabled={busy}
            style={{
              position: "absolute",
              left: `${item.box.x1 / width * 100}%`,
              top: `${item.box.y1 / height * 100}%`,
              width: `${Math.max(0, item.box.x2 - item.box.x1) / width * 100}%`,
              height: `${Math.max(0, item.box.y2 - item.box.y1) / height * 100}%`,
              border: active ? "3px solid #f59e0b" : "2px solid #4f8a5b",
              background: active ? "rgba(245, 158, 11, 0.12)" : "rgba(79, 138, 91, 0.08)",
              padding: 0,
              borderRadius: 3,
              cursor: "pointer",
            }}
          />;
        })}
      </div>}
      {detections.map((item) => <div className="wf-detection" key={item.candidateId} style={{ border: selectedDetection?.candidateId === item.candidateId ? "1px solid #4f8a5b" : undefined }}>
        <span>{item.label} · match score {(item.confidence * 100).toFixed(0)}%</span>
        <button type="button" disabled={busy} onClick={() => void segmentFurniture(item)}>Segment</button>
      </div>)}
      {maskUrl && <div className="wf-mask">
        <img src={maskUrl} alt="Proposed binary furniture mask"/>
        <span>Reviewed mask preview. Black pixels are preserved and white pixels are edited.</span>
      </div>}
      {selectedDetection && <small>Selected box: {Math.round(selectedDetection.box.x1)}, {Math.round(selectedDetection.box.y1)} to {Math.round(selectedDetection.box.x2)}, {Math.round(selectedDetection.box.y2)}</small>}
      {roomId && manualMaskImage && <button type="button" disabled={busy} onClick={saveManualMask}>
        <Check size={14}/>Save current manual mask for replacement
      </button>}
      {maskAssetId && <small>Selected mask asset: {maskAssetId}</small>}
      {roomObjects.length > 0 && <div className="wf-saved-objects">
        <strong>{roomObjects.length} persisted room object{roomObjects.length === 1 ? "" : "s"}</strong>
        {roomObjects.map((item) => {
          const segmentation = item.attributes?.segmentation as { status?: string; confidence?: number } | undefined;
          return <div className="wf-detection" key={item.id}>
            <span>{item.label} · {item.confidence == null ? "match score unavailable" : "match score " + (item.confidence * 100).toFixed(0) + "%"}
              <small> · {item.maskAssetId ? "mask saved" : "awaiting segmentation"}{item.cutoutAssetId ? " · cutout saved" : ""}{segmentation?.status ? " · " + segmentation.status : ""}</small>
            </span>
          </div>;
        })}
      </div>}
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Tag size={14}/> 3. Furniture catalog</div>
      <label>Replacement product
        <select value={productId} onChange={(event) => setProductId(event.target.value)}>
          <option value="">Select a catalog product</option>
          {products.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.category})</option>)}
        </select>
      </label>
      {products.slice(0, 5).map((item) => <div className="wf-product" key={item.id}>
        <div className="wf-product-row">
          {item.imageUrl && <img src={item.imageUrl} alt="" className="wf-product-image"/>}
          <div>
            <button type="button" className={productId === item.id ? "wf-selected" : ""} onClick={() => setProductId(item.id)}>{item.name}</button>
            <small>{item.styleTags.join(", ") || "No style tags"} · {item.dimensionsVerified ? "dimensions verified" : "dimensions unverified"}</small>
            {item.productUrl && <a href={item.productUrl} target="_blank" rel="noreferrer">Open product source</a>}
          </div>
        </div>
      </div>)}
      <form className="wf-add-product" onSubmit={addProduct}>
        <strong>Add a catalog item with source information</strong>
        <input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="Unique product ID" required/>
        <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Product name" required/>
        <div className="wf-two-fields">
          <input value={newCategory} onChange={(e) => setNewCategory(e.target.value)} placeholder="Category" required/>
          <input value={newSource} onChange={(e) => setNewSource(e.target.value)} placeholder="Brand/store/source" required/>
        </div>
        <input value={newProductUrl} onChange={(e) => setNewProductUrl(e.target.value)} placeholder="Product URL (https://…)"/>
        <input value={newImageUrl} onChange={(e) => setNewImageUrl(e.target.value)} placeholder="Product image URL (optional)"/>
        <input value={newAttribution} onChange={(e) => setNewAttribution(e.target.value)} placeholder="Image attribution / license"/>
        <input value={newStyle} onChange={(e) => setNewStyle(e.target.value)} placeholder="Style tags, comma separated"/>
        <input value={newMaterial} onChange={(e) => setNewMaterial(e.target.value)} placeholder="Colors/materials, comma separated"/>
        <div className="wf-three-fields">
          <input inputMode="decimal" value={newWidthMm} onChange={(e) => setNewWidthMm(e.target.value)} placeholder="Width mm"/>
          <input inputMode="decimal" value={newHeightMm} onChange={(e) => setNewHeightMm(e.target.value)} placeholder="Height mm"/>
          <input inputMode="decimal" value={newDepthMm} onChange={(e) => setNewDepthMm(e.target.value)} placeholder="Depth mm"/>
        </div>
        <label className="wf-inline-check">
          <input type="checkbox" checked={newDimensionsVerified} onChange={(e) => setNewDimensionsVerified(e.target.checked)}/>
          Dimensions are verified from the product source
        </label>
        <button type="submit" disabled={!apiBase || busy}>Add product</button>
      </form>
      <button type="button" disabled={!apiBase || !roomId || !maskAssetId || !productId || busy} onClick={replaceSelectedFurniture}>
        <Sparkles size={14}/>Replace selected furniture and save version
      </button>
      <small>SDXL uses catalog metadata as text guidance. Exact SKU-level visual fidelity is not guaranteed unless separately evaluated.</small>
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Sparkles size={14}/> 4. Preference feedback</div>
      <p>Round {preferenceVersion + 1}: select a product, then say how you feel about it. Negative feedback is retained separately from the derived preference profile.</p>
      {comparisonProducts.map((item) => <button
        type="button"
        key={item.id}
        className={"wf-comparison-choice" + (feedbackChoiceId === item.id ? " wf-selected" : "")}
        onClick={() => setFeedbackChoiceId(item.id)}
      >
        <span>{item.name}</span>
        <small>{item.matchReasons?.slice(0, 2).join("; ") || item.styleTags.join(", ") || item.category}</small>
      </button>)}
      <div className="wf-feedback-types" role="group" aria-label="Feedback for the selected product">
        <button type="button" aria-pressed={preferenceFeedbackType === "choose"} className={preferenceFeedbackType === "choose" ? "wf-feedback-selected" : ""} onClick={() => setPreferenceFeedbackType("choose")}>Prefer this</button>
        <button type="button" aria-pressed={preferenceFeedbackType === "dislike"} className={preferenceFeedbackType === "dislike" ? "wf-feedback-selected" : ""} onClick={() => setPreferenceFeedbackType("dislike")}>Dislike</button>
        <button type="button" aria-pressed={preferenceFeedbackType === "not_interested"} className={preferenceFeedbackType === "not_interested" ? "wf-feedback-selected" : ""} onClick={() => setPreferenceFeedbackType("not_interested")}>Not interested</button>
      </div>
      <button type="button" disabled={!apiBase || !feedbackChoiceId || comparisonProducts.length < 2 || busy} onClick={submitPreference}>
        {preferenceFeedbackType === "choose" ? "Save preference" : preferenceFeedbackType === "dislike" ? "Save dislike" : "Save not interested"}
      </button>
      {recommendations.slice(0, 3).map((item) => <div className="wf-recommendation" key={item.id}>
        <span>{item.name}</span><small>Score {item.score ?? 0}{item.matchReasons?.length ? " · " + item.matchReasons.join("; ") : ""}</small>
      </div>)}
    </div>

    <div className="wf-step">
      <div className="wf-step-title"><Bot size={14}/> 5. Design agent</div>
      <p>The bounded agent records tool steps and requires approval before calling the replacement service.</p>
      <button type="button" disabled={!apiBase || !roomId || !productId || !maskAssetId || busy} onClick={createWorkflow}>Prepare replacement plan</button>
      {workflow && <div className="wf-agent-run">
        <strong>Plan status: {workflow.status}</strong>
        {workflow.events.map((event, index) => <small key={event.tool + "-" + index}>{event.tool}: {event.status}</small>)}
        {workflow.status === "awaiting_approval" && <button type="button" disabled={busy} onClick={approveWorkflow}><Check size={14}/>Approve plan</button>}
        {workflow.status === "approved" && <button type="button" disabled={busy} onClick={executeWorkflow}><Bot size={14}/>Execute approved plan</button>}
      </div>}
    </div>

    {generatedResult && roomId && <div className="wf-step">
      <div className="wf-step-title">6. Saved versions</div>
      <p>Use this list to reopen earlier results. The latest image comparison appears in the main workspace under “Review your furniture replacement”.</p>
      <button type="button" disabled={busy} onClick={saveGeneratedVersion}>Save generated version</button>
      {designVersions.length > 0 && <div className="wf-version-list">
        <strong>{designVersions.length} saved version{designVersions.length === 1 ? "" : "s"}</strong>
        {designVersions.map((version) => <div className="wf-version" key={version.id}>
          {historicalPreview && historicalPreviewVersionId === version.id &&
            <img src={historicalPreview} alt={"Saved design version " + version.id} loading="lazy" />}
          <div><small>{new Date(version.createdAt).toLocaleString()}</small><small>Product: {version.productId || "not specified"}</small></div>
          {version.outputAssetId && <button type="button" disabled={busy} onClick={() => void previewSavedVersion(version)}>Preview</button>}
        </div>)}
      </div>}
      {sourceImage && <div className="wf-compare-grid">
        <div><span>ORIGINAL</span><img src={sourceImage} alt="Original room photograph"/></div>
        <div><span>{historicalPreview ? "SAVED VERSION" : "CURRENT RESULT"}</span><img src={historicalPreview || generatedResult} alt="Generated room replacement"/></div>
      </div>}
    </div>}
    {message && <div className="wf-message">{message}</div>}
    {error && <div className="wf-error" role="alert">{error}</div>}
  </section>;
}
