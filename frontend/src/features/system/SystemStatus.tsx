import { api } from "../../api/client";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Readiness, VersionInfo } from "../../types/api";

interface Snapshot {
  version: VersionInfo;
  readiness: Readiness;
}

async function loadSnapshot(): Promise<Snapshot> {
  const version = await api.get<VersionInfo>("/meta/version");
  const readiness = await api.get<Readiness>("/health/ready");
  return { version, readiness };
}

export function SystemStatus() {
  const { data, error, loading, reload } = useApi(loadSnapshot);

  return (
    <section className="card" aria-labelledby="status-heading">
      <div className="card-head">
        <h2 id="status-heading">System status</h2>
        <button type="button" className="btn" onClick={reload} disabled={loading}>
          Refresh
        </button>
      </div>
      {loading && <p role="status">Checking…</p>}
      {!loading && error && (
        <div role="alert" className="alert">
          <StatusPill tone="bad">Unavailable</StatusPill>
          <p>{error.message}</p>
          {error.requestId && <p>Request ID: {error.requestId}</p>}
        </div>
      )}
      {!loading && data && (
        <dl className="facts">
          <dt>Backend</dt>
          <dd>
            <StatusPill tone="ok">Online</StatusPill> v{data.version.version} (
            {data.version.environment})
          </dd>
          <dt>Database</dt>
          <dd>
            <StatusPill tone={data.readiness.database === "ok" ? "ok" : "bad"}>
              {data.readiness.database === "ok" ? "Connected" : "Error"}
            </StatusPill>
          </dd>
          <dt>Schema revision</dt>
          <dd>{data.readiness.schema_revision}</dd>
        </dl>
      )}
    </section>
  );
}
