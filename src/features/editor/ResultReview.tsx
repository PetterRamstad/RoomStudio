import { useEffect, useState } from "react";
import { Download, Maximize } from "lucide-react";
import Modal from "../../components/Modal";

type Props = { photo: string | null; result: string; onReviseMask: () => void; onReviseText: () => void };

export default function ResultReview({ photo, result, onReviseMask, onReviseText }: Props) {
  const [position, setPosition] = useState(50);
  const [ratio, setRatio] = useState(4 / 3);
  const [preview, setPreview] = useState<{ src: string; title: string } | null>(null);
  useEffect(() => setPosition(50), [result]);

  return <section className="result" aria-labelledby="result-title">
    <h2 id="result-title">{photo ? "Review your furniture replacement" : "Your generated room"}</h2>
    {photo ? <div className="compare" style={{ aspectRatio: ratio, "--ratio": ratio } as React.CSSProperties}>
      <img src={result} alt="Generated furniture replacement"/>
      <img src={photo} alt="Original room photo" style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}
        onLoad={(event) => setRatio(event.currentTarget.naturalWidth / event.currentTarget.naturalHeight || 4 / 3)}/>
      <span className="compare-tag compare-before" hidden={position < 12}>Original</span>
      <span className="compare-tag compare-after" hidden={position > 88}>Generated</span>
      <input type="range" min="0" max="100" value={position} aria-label="Compare original and generated"
        aria-valuetext={`${position}% original, ${100 - position}% generated`} onChange={(event) => setPosition(Number(event.target.value))}/>
      <span className="compare-line" style={{ left: `${position}%` }} aria-hidden="true"/>
    </div> : <div className="single-result"><img src={result} alt="Generated room"/></div>}
    <div className="result-actions">
      <a className="button button-primary" href={result} download="roomstudio-result.png"><Download size={16}/> Download image</a>
      <button type="button" className="button" aria-label="Open generated replacement at full size" onClick={() => setPreview({ src: result, title: "Generated replacement" })}><Maximize size={16}/> Enlarge result</button>
      {photo && <button type="button" className="button" aria-label="Open original room photo at full size" onClick={() => setPreview({ src: photo, title: "Original room photo" })}><Maximize size={16}/> Enlarge original</button>}
      {photo && <button type="button" className="button" onClick={onReviseMask}>Change marked area</button>}
      {photo && <button type="button" className="button" onClick={onReviseText}>Change description</button>}
    </div>
    <p className="note">{photo ? "Drag across the image to compare. Look closely at the furniture edges, the shadows and anything outside the area you marked." : "This image was made from your floor plan and description."}</p>
    {preview && <Modal title={preview.title} closeLabel="Close enlarged image preview" className="image-dialog" onClose={() => setPreview(null)}>
      <img src={preview.src} alt={preview.title}/>
    </Modal>}
  </section>;
}
