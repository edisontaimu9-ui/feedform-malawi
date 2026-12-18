import { useState } from "react";
import { ApiError, type Download } from "../api/client";
import { saveFile } from "../utils/download";
import { FormError } from "./FormError";

export interface DownloadOption {
  /** What the button says, for example "PDF". The button reads "Download PDF". */
  label: string;
  get: () => Promise<Download>;
}

/** A row of download buttons. Only one download runs at a time; a refusal is shown under the row. */
export function DownloadButtons({ title, options }: { title: string; options: DownloadOption[] }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  async function download(option: DownloadOption) {
    setBusy(option.label);
    setError(null);
    setSaved(null);
    try {
      const file = await option.get();
      saveFile(file);
      setSaved(file.filename);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div>
      <div className="row" role="group" aria-label={title}>
        {options.map((o) => (
          <button key={o.label} type="button" className="btn" disabled={busy !== null} onClick={() => download(o)}>
            {busy === o.label ? "Preparing…" : `Download ${o.label}`}
          </button>
        ))}
      </div>
      <FormError error={error} />
      {saved && <p role="status" className="muted">Downloaded {saved}.</p>}
    </div>
  );
}
