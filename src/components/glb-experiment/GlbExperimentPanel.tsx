import { useEffect, useRef, useState } from "react";
import { Download, FileBox, RotateCcw, Upload, X } from "lucide-react";
import type { Item } from "../../services/glb/roomScene";
import { exportRoomToGlb } from "../../services/glb/exportGlb";
import { disposeImportedScene, parseGlbFile, type GlbDiagnostics } from "../../services/glb/importGlb";
import GlbSceneViewer from "./GlbSceneViewer";
import * as THREE from "three";

type Props = { items: Item[]; width: number; depth: number };

export default function GlbExperimentPanel({ items, width, depth }: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const currentScene = useRef<THREE.Group | null>(null);
  const [scene, setScene] = useState<THREE.Group | null>(null);
  const [diagnostics, setDiagnostics] = useState<GlbDiagnostics | null>(null);
  const [sceneName, setSceneName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("Export your current room or import a GLB file to begin.");
  const [messageType, setMessageType] = useState<"info" | "success" | "error">("info");

  useEffect(() => () => {
    if (currentScene.current) disposeImportedScene(currentScene.current);
    currentScene.current = null;
  }, []);

  async function exportCurrentRoom() {
    if (busy) return;
    setBusy(true);
    setMessage("Building the exportable room scene…");
    setMessageType("info");
    try {
      const blob = await exportRoomToGlb({ items, width, depth });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "roomstudio-scene.glb";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setMessage(`Exported roomstudio-scene.glb (${(blob.size / 1024).toFixed(1)} KB). Import it below to test round-trip compatibility.`);
      setMessageType("success");
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : "GLB export failed.");
      setMessageType("error");
    } finally {
      setBusy(false);
    }
  }

  async function importFile(file?: File) {
    if (!file || busy) return;
    setBusy(true);
    setMessage(`Validating and importing ${file.name}…`);
    setMessageType("info");
    try {
      const parsed = await parseGlbFile(file);
      if (currentScene.current) disposeImportedScene(currentScene.current);
      currentScene.current = parsed.scene;
      setScene(parsed.scene);
      setDiagnostics(parsed.diagnostics);
      setSceneName(file.name);
      setMessage(`Imported ${file.name} successfully. The planner state has not been changed.`);
      setMessageType("success");
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : "Could not import this GLB file.");
      setMessageType("error");
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  function clearImportedScene() {
    if (currentScene.current) disposeImportedScene(currentScene.current);
    currentScene.current = null;
    setScene(null);
    setDiagnostics(null);
    setSceneName("");
    setMessage("Imported preview cleared. The current room layout is unchanged.");
    setMessageType("info");
  }

  return <section className="glb-experiment panel-card" aria-labelledby="glb-experiment-title">
    <div className="glb-experiment-heading">
      <div>
        <span className="eyebrow">EXPERIMENTAL · NO BACKEND REQUIRED</span>
        <h2 id="glb-experiment-title">3D scene interoperability</h2>
        <p>Test whether RoomStudio's editable room can be exchanged as a portable GLB scene. This does not connect to 3D Jutsu yet.</p>
      </div>
      <span className="glb-experiment-icon"><FileBox size={19}/></span>
    </div>
    <div className="glb-experiment-actions">
      <button type="button" className="result-primary-action" onClick={exportCurrentRoom} disabled={busy}>
        <Download size={15}/>{busy ? "Working…" : "Export current room (.glb)"}
      </button>
      <button type="button" className="result-secondary-action" onClick={() => fileInput.current?.click()} disabled={busy}>
        <Upload size={15}/>Import GLB
      </button>
      <input ref={fileInput} type="file" accept=".glb,model/gltf-binary,application/octet-stream" hidden onChange={event => void importFile(event.target.files?.[0])}/>
      {scene && <button type="button" className="result-secondary-action" onClick={clearImportedScene} disabled={busy}><X size={15}/>Clear preview</button>}
    </div>
    <p className={`glb-experiment-message glb-message-${messageType}`} role="status" aria-live="polite">{message}</p>
    <div className="glb-experiment-preview">
      <GlbSceneViewer scene={scene}/>
      {diagnostics && <aside className="glb-diagnostics" aria-label="Imported scene diagnostics">
        <div className="glb-diagnostics-title"><div><span className="eyebrow">IMPORTED FILE</span><strong>{sceneName}</strong></div><button type="button" title="Clear imported scene" aria-label="Clear imported scene" onClick={clearImportedScene}><X size={15}/></button></div>
        <div className="glb-metric-grid">
          <div><span>Meshes</span><strong>{diagnostics.meshCount}</strong></div>
          <div><span>Objects</span><strong>{diagnostics.objectCount}</strong></div>
          <div><span>Materials</span><strong>{diagnostics.materialCount}</strong></div>
        </div>
        <div className="glb-dimensions"><strong>Bounding box</strong><span>{diagnostics.bounds.width.toFixed(2)} × {diagnostics.bounds.height.toFixed(2)} × {diagnostics.bounds.depth.toFixed(2)}</span><small>GLTF scene units, conventionally metres for this experiment.</small></div>
        <details className="glb-object-names"><summary>Object names ({diagnostics.names.length} shown)</summary><ul>{diagnostics.names.map((name, index) => <li key={`${name}-${index}`}>{name}</li>)}</ul></details>
      </aside>}
    </div>
    <div className="glb-experiment-note"><RotateCcw size={14}/><span>Imported files are preview-only. They never overwrite the editable room layout, photo, mask, generated image, or InSpatio state. File processing happens locally in this browser.</span></div>
  </section>;
}
