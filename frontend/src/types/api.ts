export interface ErrorDetail {
  field: string;
  issue: string;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: ErrorDetail[];
    request_id: string | null;
  };
}

export interface Readiness {
  status: string;
  database: string;
  schema_revision: string;
}

export interface VersionInfo {
  app: string;
  version: string;
  api_version: string;
  environment: string;
}
