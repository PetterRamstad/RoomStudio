import { useRef, useState } from "react";
import { Download, FolderOpen, RotateCcw } from "lucide-react";
import Modal from "../../components/Modal";
import { parseProject, SAMPLE_PROJECT, serializeProject, type Project } from "../../project";
import GlbPanel from "./GlbPanel";

type Props = { project: Project; onOpen: (project: Project) => void; onClose: () => void };

export default function FilesDialog({ project, onOpen, onClose }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(serializeProject(project), null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "room-design.json";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function open(file?: File) {
    if (!file) return;
    try {
      let data: unknown;
      try {
        data = JSON.parse(await file.text());
      } catch {
        throw new Error("This file is not valid JSON. Choose a .json file exported from RoomStudio.");
      }
      onOpen(parseProject(data));
      setMessage({ text: `Opened ${file.name}. Use Undo to go back to your previous layout.`, error: false });
    } catch (cause) {
      setMessage({ text: cause instanceof Error ? cause.message : "Could not open this file.", error: true });
    } finally {
      if (input.current) input.current.value = "";
    }
  }

  return <Modal title="Files" closeLabel="Close files" className="files-dialog" onClose={onClose}>
    <section>
      <h3>Room layout</h3>
      <p className="note">Your layout is saved in this browser as you work. Save a file to keep a copy or move it to another computer.</p>
      <div className="button-row">
        <button type="button" className="button button-primary" onClick={download}><Download size={16}/> Save layout file</button>
        <button type="button" className="button" onClick={() => input.current?.click()}><FolderOpen size={16}/> Open layout file</button>
        <button type="button" className="button" onClick={() => {
          onOpen(SAMPLE_PROJECT);
          setMessage({ text: "The sample room is back. Use Undo to return to your layout.", error: false });
        }}><RotateCcw size={16}/> Start from the sample room</button>
        <input ref={input} type="file" accept=".json,application/json" hidden aria-label="Layout file" onChange={(event) => void open(event.target.files?.[0])}/>
      </div>
      {message && <p className={`alert ${message.error ? "alert-error" : "alert-info"}`} role={message.error ? "alert" : "status"}>{message.text}</p>}
    </section>
    <GlbPanel items={project.layout.items} width={project.layout.room.width} depth={project.layout.room.depth}/>
  </Modal>;
}
