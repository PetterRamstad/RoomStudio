import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

type Props = { title: string; closeLabel: string; className?: string; onClose: () => void; children: ReactNode };

/** The browser's own modal dialog: it traps focus, closes on Escape and gives focus back to the opener. */
export default function Modal({ title, closeLabel, className = "", onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (!dialog.open) dialog.showModal();
    return () => {
      dialog.close();
      opener?.focus();
    };
  }, []);

  return <dialog
    ref={ref} className={`modal ${className}`} aria-label={title}
    onCancel={(event) => { event.preventDefault(); onClose(); }}
    onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}
  >
    <div className="modal-body">
      <header><h2>{title}</h2><button type="button" className="button" aria-label={closeLabel} onClick={onClose}><X size={16}/> Close</button></header>
      {children}
    </div>
  </dialog>;
}
