import { useEffect, useRef, useState } from "react";
import { Download, Upload, X } from "lucide-react";
import type { Item } from "../../services/glb/roomScene";
import { exportRoomToGlb } from "../../services/glb/exportGlb";
import { disposeImportedScene, parseGlbFile, type GlbDiagnostics } from "../../services/glb/importGlb";
import GlbSceneViewer from "./GlbSceneViewer";
import * as THREE from "three";

type Props = { items: Item[]; width: number; depth: number };

export default function GlbPanel({ items, width, depth }: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const currentScene = useRef<THREE.Group | null>(null);
  const [scene, setScene] = useState<THREE.Group | null>(null);
  const [diagnostics, setDiagnostics] = useState<GlbDiagnostics | null>(null);
  const [sceneName, setSceneName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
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
      setMessage(`Exported roomstudio-scene.glb (${(blob.size / 1024).toFixed(1)} KB).`);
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
      setMessage(`Imported ${file.name} successfully. Your layout has not changed.`);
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
    setMessage("Preview cleared.");
    setMessageType("info");
  }

  return <section className="glb" aria-labelledby="glb-title">
    <h3 id="glb-title">3D model</h3>
    <p className="note">Export the room as a GLB file for Blender and other 3D tools. You can also preview a GLB file here. A preview never changes your layout, and files stay on this computer.</p>
    <div className="button-row">
      <button type="button" className="button button-primary" onClick={exportCurrentRoom} disabled={busy}>
        <Download size={16}/>{busy ? "Working…" : "Export room as GLB"}
      </button>
      <button type="button" className="button" onClick={() => fileInput.current?.click()} disabled={busy}><Upload size={16}/>Preview a GLB file</button>
      {scene && <button type="button" className="button" onClick={clearImportedScene} disabled={busy}><X size={16}/>Clear preview</button>}
      <input ref={fileInput} type="file" accept=".glb,model/gltf-binary,application/octet-stream" hidden aria-label="GLB file" onChange={event => void importFile(event.target.files?.[0])}/>
    </div>
    {message && <p className={`alert ${messageType === "error" ? "alert-error" : "alert-info"}`} role="status" aria-live="polite">{message}</p>}
    {scene && <GlbSceneViewer scene={scene}/>}
    {diagnostics && <div className="glb-facts" aria-label="Imported scene details">
      <strong>{sceneName}</strong>
      <dl>
        <div><dt>Meshes</dt><dd>{diagnostics.meshCount}</dd></div>
        <div><dt>Objects</dt><dd>{diagnostics.objectCount}</dd></div>
        <div><dt>Materials</dt><dd>{diagnostics.materialCount}</dd></div>
        <div><dt>Size</dt><dd>{diagnostics.bounds.width.toFixed(2)} × {diagnostics.bounds.height.toFixed(2)} × {diagnostics.bounds.depth.toFixed(2)}</dd></div>
      </dl>
      <details><summary>Object names ({diagnostics.names.length})</summary><ul>{diagnostics.names.map((name, index) => <li key={`${name}-${index}`}>{name}</li>)}</ul></details>
    </div>}
  </section>;
}
