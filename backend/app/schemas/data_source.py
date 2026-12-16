from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["laboratory", "published_reference", "supplier_provided", "user_estimate"]
Str = Annotated[str, Field(min_length=1)]


class DataSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: SourceType
    title: Annotated[str, Field(min_length=1, max_length=300)]
    publisher: Annotated[str, Field(max_length=200)] | None = None
    publication_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    edition: Annotated[str, Field(max_length=100)] | None = None
    url: Annotated[str, Field(max_length=2000)] | None = None
    citation_text: str | None = None
    lab_name: Annotated[str, Field(max_length=200)] | None = None
    sample_reference: Annotated[str, Field(max_length=200)] | None = None
    notes: str | None = None


class DataSourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: SourceType | None = None
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    publisher: Annotated[str, Field(max_length=200)] | None = None
    publication_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    edition: Annotated[str, Field(max_length=100)] | None = None
    url: Annotated[str, Field(max_length=2000)] | None = None
    citation_text: str | None = None
    lab_name: Annotated[str, Field(max_length=200)] | None = None
    sample_reference: Annotated[str, Field(max_length=200)] | None = None
    notes: str | None = None


class DataSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_type: SourceType
    title: str
    publisher: str | None
    publication_year: int | None
    edition: str | None
    url: str | None
    citation_text: str | None
    lab_name: str | None
    sample_reference: str | None
    notes: str | None
