import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Bot, Check, Database, History, Plug, ScanSearch, Sparkles, Tag, ThumbsUp } from "lucide-react";
import { requestBlob, ApiRequestError, requestJson as sharedRequestJson } from "../../api/client";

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
  onConnection: (connection: "demo" | "checking" | "online" | "offline") => void;
  onTargetFurniture: (name: string) => void;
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

/** Turns server states such as not_configured into words. */
const plainState = (state?: string) => state === "not_configured" ? "not set up" : (state || "unknown").replace(/_/g, " ");

export default function RoomStudioWorkflow({
  onConnection,
  onTargetFurniture,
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
  const [newId, setNewId] = useState("");
  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [newStyle, setNewStyle] = useState("");
  const [newMaterial, setNewMaterial] = useState("");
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
    onConnection("checking");
    setDependencyError("");
    try {
      const result = await requestJson<DependencyStatus>(api("/api/dependencies/status"));
      setDependencyStatus(result);
      onConnection("online");
    } catch (caught) {
      setDependencyError(caught instanceof Error ? caught.message : "Could not check the server.");
      setDependencyStatus(null);
      // An HTTP error still means that a server answered, for example when it asks for a token.
      onConnection(caught instanceof ApiRequestError ? "online" : "offline");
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
      setMessage("Room saved on your server.");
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
      setMessage("Your painted area is ready. Choose a product, then replace.");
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
          id: newId.trim() || `${newName.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80) || "product"}-${Date.now().toString(36)}`,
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
        : "No furniture found. Paint over the piece yourself instead.");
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
      onTargetFurniture(detection.label);
      setMaskAssetId(result.maskAsset.id);
      setMaskUrl(previewUrl);
      if (result.object) {
        setRoomObjects((current) => [
          ...current.filter((item) => item.id !== result.object?.id),
          result.object as RoomObject,
        ]);
      }
      setMessage("Marked the " + detection.label + ". Check the preview before you replace it.");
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
      setMessage("Replacement saved. Compare it with your photo in the result view.");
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
      setMessage("The plan is ready. Nothing is generated before you approve it.");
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
      setMessage("Plan approved. Run it when you are ready.");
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
      setMessage("Replacement saved. Compare it with your photo in the result view.");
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
      setMessage("Version saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the design version.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="tools">
    <h2>More tools</h2>
    {message && <p className="alert alert-info" role="status">{message}</p>}
    {error && <p className="alert alert-error" role="alert">{error}</p>}
    <details className="tool">
      <summary><Plug size={16}/> Connection</summary>
      <div className="tool-body">
      <label className="field"><span>Access token (optional)</span>
        <input
          type="password"
          autoComplete="off"
          value={apiToken}
          onChange={(event) => onApiTokenChange(event.target.value)}
          placeholder="Only if the server asks for one"
        />
      </label>
      <p className="note">The token is forgotten when you close or reload this page.</p>
      <button type="button" disabled={!apiBase || checkingDependencies} onClick={() => void refreshDependencies()}>
        {checkingDependencies ? "Checking…" : "Check again"}
      </button>
      {dependencyStatus && <>
        <div className="wf-service-row"><span>Local API</span><strong>{plainState(dependencyStatus.localApi?.state)}</strong></div>
        <div className="wf-service-row"><span>Image generation (SwarmUI)</span><strong>{plainState(dependencyStatus.swarmui?.state)}</strong></div>
        <div className="wf-service-row"><span>Furniture detection (DINOv3)</span><strong>{dependencyStatus.vision?.state === "ready_for_smoke_test" ? "set up, not tested" : "not set up"}</strong></div>
        <div className="wf-service-row"><span>Viewpoint video (InSpatio)</span><strong>{dependencyStatus.inspatio?.ready ? "set up, not tested" : plainState(dependencyStatus.inspatio?.state)}</strong></div>
        <small>{dependencyStatus.note || "Readiness and reachability checks are not inference quality tests."}</small>
      </>}
      {dependencyError && <p className="alert alert-error" role="alert">{dependencyError}</p>}
      </div>
    </details>

    <details className="tool">
      <summary><Database size={16}/> Save the room project</summary>
      <div className="tool-body">
      <p>{roomId ? "This room is saved on your server." : "Stores the photo on your server. The tools below need a saved room."}</p>
      <button type="button" disabled={!apiBase || !sourceImage || Boolean(roomId) || busy} onClick={saveRoom}>
        <Database size={14}/>{roomId ? "Room saved" : "Save room"}
      </button>
      </div>
    </details>

    <details className="tool">
      <summary><ScanSearch size={16}/> Find furniture automatically</summary>
      <div className="tool-body">
      <p>Suggests furniture in your photo and marks it for you. Check the marked area before you replace anything.</p>
      <label className="field"><span>Look for</span>
        <select value={detectionScope} onChange={(event) => {
          setDetectionScope(event.target.value as "all" | "selected");
          setDetections([]); setSelectedDetection(null); setMaskAssetId(""); setMaskUrl("");
        }} disabled={busy}>
          <option value="all">All furniture</option>
          <option value="selected">Only: {selectedFurniture}</option>
        </select>
      </label>
      <button type="button" disabled={!apiBase || !roomId || !sourceImage || busy} onClick={detectFurniture}>
        <ScanSearch size={14}/>{busy ? "Working…" : detectionScope === "all" ? "Find all furniture" : "Find " + selectedFurniture.toLowerCase()}
      </button>
      {detections.length > 0 && <small>{detections.length} found. Choose the piece you want to replace.</small>}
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
            title={`${item.label}, match score ${Math.round(item.confidence * 100)}%`}
            onClick={() => setSelectedDetection(item)}
            disabled={busy}
            style={{
              position: "absolute",
              left: `${item.box.x1 / width * 100}%`,
              top: `${item.box.y1 / height * 100}%`,
              width: `${Math.max(0, item.box.x2 - item.box.x1) / width * 100}%`,
              height: `${Math.max(0, item.box.y2 - item.box.y1) / height * 100}%`,
              border: active ? "3px solid #f2b705" : "2px solid #24503c",
              background: active ? "rgba(242, 183, 5, 0.22)" : "rgba(36, 80, 60, 0.12)",
              padding: 0,
              borderRadius: 3,
              cursor: "pointer",
            }}
          />;
        })}
      </div>}
      {detections.map((item) => <div className="wf-detection" key={item.candidateId} style={{ border: selectedDetection?.candidateId === item.candidateId ? "1px solid #24503c" : undefined }}>
        <span>{item.label}, match score {(item.confidence * 100).toFixed(0)}%</span>
        <button type="button" disabled={busy} onClick={() => void segmentFurniture(item)}>Mark this</button>
      </div>)}
      {maskUrl && <div className="wf-mask">
        <img src={maskUrl} alt="Proposed binary furniture mask"/>
        <span>White is replaced, black is kept.</span>
      </div>}
      {roomId && manualMaskImage && <button type="button" disabled={busy} onClick={saveManualMask}>
        <Check size={14}/>Use my painted area
      </button>}
      {maskAssetId && <small>A marked area is ready for the catalog product.</small>}
      {roomObjects.length > 0 && <div className="wf-saved-objects">
        <strong>{roomObjects.length} saved piece{roomObjects.length === 1 ? "" : "s"}</strong>
        {roomObjects.map((item) => {
          const segmentation = item.attributes?.segmentation as { status?: string; confidence?: number } | undefined;
          return <div className="wf-detection" key={item.id}>
            <span>{item.label}, {item.confidence == null ? "match score unavailable" : "match score " + (item.confidence * 100).toFixed(0) + "%"}
              <small>, {item.maskAssetId ? "mask saved" : "not marked yet"}{item.cutoutAssetId ? ", cutout saved" : ""}{segmentation?.status ? ", " + segmentation.status : ""}</small>
            </span>
          </div>;
        })}
      </div>}
      </div>
    </details>

    <details className="tool">
      <summary><Tag size={16}/> Use a catalog product</summary>
      <div className="tool-body">
      <label className="field"><span>Replacement product</span>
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
            <small>{item.styleTags.join(", ") || "No style tags"}, {item.dimensionsVerified ? "dimensions verified" : "dimensions unverified"}</small>
            {item.productUrl && <a href={item.productUrl} target="_blank" rel="noreferrer">Open product source</a>}
          </div>
        </div>
      </div>)}
      <details className="nested">
      <summary>Add a product to the catalog</summary>
      <form className="wf-add-product" onSubmit={addProduct}>
        <input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="Product ID (optional)" aria-label="Product ID"/>
        <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Product name" aria-label="Product name" required/>
        <div className="wf-two-fields">
          <input value={newCategory} onChange={(e) => setNewCategory(e.target.value)} placeholder="Category" aria-label="Category" required/>
          <input value={newSource} onChange={(e) => setNewSource(e.target.value)} placeholder="Brand/store/source" aria-label="Brand/store/source" required/>
        </div>
        <input value={newProductUrl} onChange={(e) => setNewProductUrl(e.target.value)} placeholder="Product URL (https://…)" aria-label="Product URL"/>
        <input value={newImageUrl} onChange={(e) => setNewImageUrl(e.target.value)} placeholder="Product image URL (optional)" aria-label="Product image URL"/>
        <input value={newAttribution} onChange={(e) => setNewAttribution(e.target.value)} placeholder="Image attribution / license" aria-label="Image attribution / license"/>
        <input value={newStyle} onChange={(e) => setNewStyle(e.target.value)} placeholder="Style tags, comma separated" aria-label="Style tags, comma separated"/>
        <input value={newMaterial} onChange={(e) => setNewMaterial(e.target.value)} placeholder="Colors/materials, comma separated" aria-label="Colors/materials, comma separated"/>
        <div className="wf-three-fields">
          <input inputMode="decimal" value={newWidthMm} onChange={(e) => setNewWidthMm(e.target.value)} placeholder="Width mm" aria-label="Width mm"/>
          <input inputMode="decimal" value={newHeightMm} onChange={(e) => setNewHeightMm(e.target.value)} placeholder="Height mm" aria-label="Height mm"/>
          <input inputMode="decimal" value={newDepthMm} onChange={(e) => setNewDepthMm(e.target.value)} placeholder="Depth mm" aria-label="Depth mm"/>
        </div>
        <label className="wf-inline-check">
          <input type="checkbox" checked={newDimensionsVerified} onChange={(e) => setNewDimensionsVerified(e.target.checked)}/>
          Dimensions are verified from the product source
        </label>
        <button type="submit" disabled={!apiBase || busy}>Add product</button>
      </form>
      </details>
      <button type="button" disabled={!apiBase || !roomId || !maskAssetId || !productId || busy} onClick={replaceSelectedFurniture}>
        <Sparkles size={14}/>Replace with this product and save
      </button>
      <small>Needs a saved room and a marked area. The model works from the product description, so the result will resemble the product, not copy it exactly.</small>
      </div>
    </details>

    <details className="tool">
      <summary><ThumbsUp size={16}/> Teach it your taste</summary>
      <div className="tool-body">
      <p>Round {preferenceVersion + 1}: choose a product and say what you think. Later suggestions follow your answers.</p>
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
        <span>{item.name}</span><small>Score {item.score ?? 0}{item.matchReasons?.length ? ", " + item.matchReasons.join("; ") : ""}</small>
      </div>)}
      </div>
    </details>

    <details className="tool">
      <summary><Bot size={16}/> Design agent</summary>
      <div className="tool-body">
      <p>Prepares a replacement plan for you to approve. Nothing is generated before you say yes.</p>
      <button type="button" disabled={!apiBase || !roomId || !productId || !maskAssetId || busy} onClick={createWorkflow}>Prepare replacement plan</button>
      {workflow && <div className="wf-agent-run">
        <strong>Plan status: {workflow.status}</strong>
        {workflow.events.map((event, index) => <small key={event.tool + "-" + index}>{event.tool}: {event.status}</small>)}
        {workflow.status === "awaiting_approval" && <button type="button" disabled={busy} onClick={approveWorkflow}><Check size={14}/>Approve plan</button>}
        {workflow.status === "approved" && <button type="button" disabled={busy} onClick={executeWorkflow}><Bot size={14}/>Execute approved plan</button>}
      </div>}
      </div>
    </details>

    {roomId && (generatedResult || designVersions.length > 0) && <details className="tool">
      <summary><History size={16}/> Saved versions</summary>
      <div className="tool-body">
      <p>Earlier results for this room.</p>
      <button type="button" disabled={busy || !generatedResult} onClick={saveGeneratedVersion}>Save generated version</button>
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
        <div><span>Original</span><img src={sourceImage} alt="Original room photograph"/></div>
        <div><span>{historicalPreview ? "Saved version" : "Current result"}</span><img src={historicalPreview || generatedResult || sourceImage} alt="Generated room replacement"/></div>
      </div>}
      </div>
    </details>}
  </div>;
}
