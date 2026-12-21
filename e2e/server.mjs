// Serves the built frontend the way frontend/nginx.conf does, and passes /api to the backend.
// The security headers are read from nginx.conf itself, so the browser tests always run under
// the policy that production uses. (Docker is not needed.)
import { readFileSync, existsSync, statSync, createReadStream } from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const dist = path.resolve(here, process.env.E2E_DIST ?? "../frontend/dist");
const port = Number(process.env.E2E_WEB_PORT ?? 4173);
const api = new URL(process.env.E2E_API_URL ?? "http://127.0.0.1:8000");

const conf = readFileSync(path.resolve(here, "../frontend/nginx.conf"), "utf8");
const headers = {};
for (const m of conf.matchAll(/add_header\s+(\S+)\s+"([^"]*)"\s+always;/g)) {
  // Only the headers of `location /` (the page), not those of the 413 answer.
  if (!/^(Cache-Control)$/i.test(m[1])) headers[m[1]] = m[2];
}
if (!headers["Content-Security-Policy"]) throw new Error("nginx.conf has no Content-Security-Policy");

const types = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".json": "application/json",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

http
  .createServer((req, res) => {
    const url = new URL(req.url ?? "/", "http://x");
    if (url.pathname.startsWith("/api/")) {
      const upstream = http.request(
        {
          host: api.hostname,
          port: api.port,
          method: req.method,
          path: req.url,
          headers: { ...req.headers, host: req.headers.host ?? "" },
        },
        (up) => {
          res.writeHead(up.statusCode ?? 502, up.headers);
          up.pipe(res);
        },
      );
      upstream.on("error", () => {
        res.writeHead(502, { "content-type": "application/json" });
        res.end('{"error":{"code":"BAD_GATEWAY"}}');
      });
      req.pipe(upstream);
      return;
    }
    let file = path.join(dist, decodeURIComponent(url.pathname));
    if (!file.startsWith(dist) || !existsSync(file) || !statSync(file).isFile()) {
      file = path.join(dist, "index.html"); // try_files $uri /index.html
    }
    res.writeHead(200, { "content-type": types[path.extname(file)] ?? "application/octet-stream", ...headers });
    createReadStream(file).pipe(res);
  })
  .listen(port, "127.0.0.1", () => console.log(`web on http://127.0.0.1:${port}, api ${api.origin}`));
