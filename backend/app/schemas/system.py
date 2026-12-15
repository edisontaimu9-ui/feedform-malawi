from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    schema_revision: str


class VersionResponse(BaseModel):
    app: str
    version: str
    api_version: str
    environment: str
