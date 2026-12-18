import type { Download } from "../api/client";

/** Hands a downloaded file to the browser, which saves it under the name the server gave. */
export function saveFile({ blob, filename }: Download): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Revoked later: some mobile browsers have not started the download when click() returns.
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
