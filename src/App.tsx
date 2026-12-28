import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { FolderOpen, Redo2, Undo2 } from "lucide-react";
import EditorWorkspace, { type Connection } from "./features/editor/EditorWorkspace";
import PlannerWorkspace from "./features/planner/PlannerWorkspace";
import { useLayout, useUndoShortcuts } from "./features/planner/useLayout";
import { loadProject, saveProject, type Project } from "./project";

const FilesDialog = lazy(() => import("./features/files/FilesDialog"));
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export default function App() {
  const [initial] = useState(loadProject);
  const { layout, change, undo, redo, canUndo, canRedo } = useLayout(() => initial.layout);
  const [roomType, setRoomType] = useState(initial.roomType);
  const [style, setStyle] = useState(initial.style);
  const [brief, setBrief] = useState(initial.brief);
  const [workspace, setWorkspace] = useState<"planner" | "editor">("planner");
  const [filesOpen, setFilesOpen] = useState(false);
  const [saved, setSaved] = useState(true);
  const [connection, setConnection] = useState<Connection>(API_BASE ? "checking" : "demo");
  const planning = workspace === "planner";
  useUndoShortcuts(planning && !filesOpen, undo, redo);

  useEffect(() => {
    const save = () => setSaved(saveProject({ layout, roomType, style, brief }));
    const timer = window.setTimeout(save, 250);
    window.addEventListener("pagehide", save);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("pagehide", save);
    };
  }, [layout, roomType, style, brief]);

  const openProject = useCallback((project: Project) => {
    change(() => project.layout);
    setRoomType(project.roomType);
    setStyle(project.style);
    setBrief(project.brief);
  }, [change]);

  return <div className="app">
    <header className="topbar">
      <h1 className="wordmark"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M3 3h18v18h-7M3 3v18h5M8 21a6 6 0 0 1 6-6v6"/></svg>RoomStudio</h1>
      <nav className="workspaces" aria-label="Workspace">
        <button type="button" aria-pressed={planning} onClick={() => setWorkspace("planner")}>Planner</button>
        <button type="button" aria-pressed={!planning} onClick={() => setWorkspace("editor")}>Furniture editor</button>
      </nav>
      <div className="topbar-actions">
        {!saved && <span className="unsaved" role="status">Not saved. Use Files to keep a copy.</span>}
        {planning && <>
          <button type="button" className="button icon-button" aria-label="Undo" title="Undo (Ctrl+Z)" disabled={!canUndo} onClick={undo}><Undo2 size={18}/></button>
          <button type="button" className="button icon-button" aria-label="Redo" title="Redo (Ctrl+Shift+Z)" disabled={!canRedo} onClick={redo}><Redo2 size={18}/></button>
        </>}
        <button type="button" className="button" onClick={() => setFilesOpen(true)}><FolderOpen size={18}/> Files</button>
      </div>
    </header>
    {/* Both workspaces stay mounted, so the photo, the painted area and the camera survive a switch. */}
    <main hidden={!planning}><PlannerWorkspace layout={layout} change={change} roomType={roomType} onRoomType={setRoomType}/></main>
    <main hidden={planning}><EditorWorkspace apiBase={API_BASE} connection={connection} onConnection={setConnection} layout={layout}
      roomType={roomType} style={style} onStyle={setStyle} brief={brief} onBrief={setBrief}/></main>
    {filesOpen && <Suspense fallback={null}><FilesDialog project={{ layout, roomType, style, brief }} onOpen={openProject} onClose={() => setFilesOpen(false)}/></Suspense>}
  </div>;
}
