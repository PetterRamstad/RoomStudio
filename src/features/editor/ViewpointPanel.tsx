import { useEffect, useRef, useState } from "react";
import { Camera } from "lucide-react";
import { ApiRequestError, requestBlob, requestJson, waitFor } from "../../api/client";

type Props = {
  apiBase: string; apiToken: string; photo: string | null; result: string | null;
  roomId: string | null; onRoomId: (id: string) => void; roomType: string;
};
type Job = { jobId: string; state: string; elapsedSeconds?: number | null; logTail?: string; error?: string; resultUrl?: string; roomId?: string };

/** Experimental viewpoint video from one photo, made by the separate InSpatio worker. */
export default function ViewpointPanel({ apiBase, apiToken, photo, result, roomId, onRoomId, roomType }: Props) {
  const [trajectory, setTrajectory] = useState("orbit");
  const [source, setSource] = useState<"original" | "generated">("original");
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [video, setVideo] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => { if (video?.startsWith("blob:")) URL.revokeObjectURL(video); }, [video]);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => { if (!result) setSource("original"); }, [result]);

  async function waitForSpatialJob(jobId: string, signal: AbortSignal) {
    const deadline = Date.now() + 30 * 60 * 1000;
    let consecutiveErrors = 0;
    while (Date.now() < deadline) {
      let current: Job;
      try {
        current = await requestJson<Job>(
          `${apiBase}/api/spatial/inspatio/jobs/${encodeURIComponent(jobId)}`,
          { signal },
          apiToken,
        );
        consecutiveErrors = 0;
        setJob(current);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") throw error;
        if (error instanceof ApiRequestError && error.status < 500) throw error;
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          throw new Error(
            `Could not reconnect to InSpatio after five attempts. Job ${jobId} is retained and may still be running. Use "Check on the job again" to reconnect. Details: ${error instanceof Error ? error.message : "network error"}`,
          );
        }
        setMessage(`Temporary connection issue while checking job ${jobId}. Retrying (${consecutiveErrors}/5)…`);
        await waitFor(Math.min(2500 * (2 ** (consecutiveErrors - 1)), 10000), signal);
        continue;
      }

      if (current.state !== "queued" && current.state !== "running") return current;
      await waitFor(2500, signal);
    }
    setMessage(`Stopped polling after 30 minutes. Job ${jobId} is retained in the backend and may still be running. Use "Check on the job again" to reconnect.`);
    return null;
  }

  async function finishSpatialResult(current: Job | null, signal: AbortSignal) {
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
    setVideo(URL.createObjectURL(video));
    setMessage(`Viewpoint video completed in ${current.elapsedSeconds ?? "an unknown amount of time"} seconds.`);
  }

  async function watchSpatialJob(jobId: string, controller: AbortController) {
    try {
      const current = await waitForSpatialJob(jobId, controller.signal);
      await finishSpatialResult(current, controller.signal);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setMessage(`Stopped waiting for InSpatio job ${jobId}. The backend job may continue; use "Check on the job again" to reconnect.`);
      } else {
        setMessage(error instanceof Error ? error.message : "Could not reach the InSpatio worker. The job ID is retained.");
      }
    } finally {
      if (abort.current === controller) abort.current = null;
      setBusy(false);
    }
  }

  async function explore() {
    if (!apiBase) {
      setMessage("Viewpoint video needs the local RoomStudio server.");
      return;
    }
    const image = source === "generated" ? result : photo;
    if (!image) {
      setMessage(source === "generated" ? "Generate an image first, or choose the original room photo." : "Add a room photo first.");
      return;
    }
    if (source === "generated" && !roomId) {
      setMessage("Save the room project first, so the generated image can be stored with it.");
      return;
    }
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true);
    setVideo(null);
    setJob(null);
    setMessage("");
    try {
      const initial = await requestJson<Job>(`${apiBase}/api/spatial/inspatio/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sourceImage: image, inputSource: source, trajectory: trajectory, roomId: roomId || undefined, roomType }),
        signal: controller.signal,
      }, apiToken);
      setJob(initial);
      if (initial.roomId && !roomId) onRoomId(initial.roomId);
      await watchSpatialJob(initial.jobId, controller);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setMessage("Stopped waiting for the InSpatio start request. If the backend accepted the request before cancellation, its job may continue.");
      } else {
        setMessage(error instanceof Error ? error.message : "Could not start the InSpatio worker.");
      }
      if (abort.current === controller) abort.current = null;
      setBusy(false);
    }
  }

  async function resume() {
    const jobId = job?.jobId;
    if (!apiBase || typeof jobId !== "string" || !jobId || busy) return;
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true);
    setMessage("");
    await watchSpatialJob(jobId, controller);
  }

  const image = source === "generated" ? result : photo;
  const unfinished = job && ["queued", "running"].includes(job.state);

  return <details className="tool">
    <summary><Camera size={16}/> Viewpoint video <span className="tag">Experimental</span></summary>
    <div className="tool-body">
      <p className="note">Makes a short video that moves through your photo. The model guesses what it cannot see, so it is not an accurate 3D copy of the room.</p>
      <label className="field"><span>Image to use</span>
        <select value={source} onChange={(event) => setSource(event.target.value as "original" | "generated")} disabled={busy}>
          <option value="original">Original room photo</option>
          <option value="generated" disabled={!result}>Generated image{result ? "" : " (generate one first)"}</option>
        </select>
      </label>
      <label className="field"><span>Camera movement</span>
        <select value={trajectory} onChange={(event) => setTrajectory(event.target.value)} disabled={busy}>
          <option value="orbit">Orbit</option><option value="zoom">Zoom</option><option value="static">Static</option>
        </select>
      </label>
      <button type="button" className="button" onClick={explore} disabled={!apiBase || busy || !image}>{busy ? "Making the video…" : "Make viewpoint video"}</button>
      {busy && job && <button type="button" className="button" onClick={() => abort.current?.abort()}>Stop waiting</button>}
      {!busy && unfinished && <button type="button" className="button" onClick={resume}>Check on the job again</button>}
      {job && <p className="note">Job {job.jobId}: {job.state}{job.elapsedSeconds != null ? `, ${job.elapsedSeconds} seconds` : ""}</p>}
      {job?.logTail && <details><summary>Log</summary><pre className="log">{job.logTail}</pre></details>}
      {message && <p className="alert alert-info" role="status">{message}</p>}
      {video && <><video controls playsInline src={video}/><a href={video} target="_blank" rel="noreferrer">Open the video in a new tab</a></>}
    </div>
  </details>;
}
