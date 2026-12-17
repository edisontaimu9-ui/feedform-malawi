from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import Code, Concentration, DbId, Quantity

SpecStatus = Literal["draft", "approved", "archived"]
# No NUL: PostgreSQL cannot store it.
Text = Annotated[str, Field(pattern=r"^[^\x00]*$")]
Name = Annotated[Text, Field(min_length=1, max_length=150)]
Version = Annotated[Text, Field(min_length=1, max_length=40)]
Breed = Annotated[Text, Field(max_length=150)]
Notes = Annotated[Text, Field(max_length=4000)]


class RequirementIn(BaseModel):
    """Limits for one nutrient, in the nutrient's own unit. At least one value is needed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    minimum: Concentration | None = None
    target: Concentration | None = None
    maximum: Concentration | None = None
    notes: Notes | None = None

    @field_validator("notes")
    @classmethod
    def _blank_notes(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _ordered(self) -> "RequirementIn":
        low, mid, high = self.minimum, self.target, self.maximum
        if low is None and mid is None and high is None:
            raise ValueError("Give a minimum, a target, a maximum or any combination")
        if low is not None and mid is not None and low > mid:
            raise ValueError("minimum must not be greater than target")
        if mid is not None and high is not None and mid > high:
            raise ValueError("target must not be greater than maximum")
        if low is not None and high is not None and low > high:
            raise ValueError("minimum must not be greater than maximum")
        return self


class SpecificationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Name
    version: Version = "1"
    feeding_stage_code: Code
    breed_or_strain: Breed | None = None
    # Required: a requirement without a stated source is not accepted.
    data_source_id: DbId
    publication_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    notes: Notes | None = None
    # Optional starting requirements, keyed by nutrient code.
    requirements: Annotated[dict[Code, RequirementIn], Field(max_length=60)] = Field(
        default_factory=dict
    )

    @field_validator("breed_or_strain", "notes")
    @classmethod
    def _blank(cls, value: str | None) -> str | None:
        return value or None


class SpecificationUpdate(BaseModel):
    """Only the fields sent are changed. Requirements have their own endpoints."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Name | None = None
    version: Version | None = None
    feeding_stage_code: Code | None = None
    breed_or_strain: Breed | None = None
    data_source_id: DbId | None = None
    publication_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    notes: Notes | None = None
    status: SpecStatus | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "SpecificationUpdate":
        for field in ("name", "version", "feeding_stage_code", "data_source_id", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be removed")
        return self


class SpecificationCopy(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Name
    version: Version = "1"


class StageRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class SourceRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source_type: str
    publisher: str | None
    publication_year: int | None
    edition: str | None


class RequirementOut(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    basis: str
    minimum: Quantity | None
    target: Quantity | None
    maximum: Quantity | None
    notes: str | None


class SpecificationSummary(BaseModel):
    id: int
    name: str
    version: str
    feeding_stage: StageRef
    breed_or_strain: str | None
    source: SourceRef
    publication_year: int | None
    status: SpecStatus
    is_user_edited: bool
    requirement_count: int
    # The one digestible basis this specification uses, if it has digestible requirements.
    digestible_basis: str | None
    created_at: datetime
    updated_at: datetime


class SpecificationDetail(SpecificationSummary):
    notes: str | None
    requirements: list[RequirementOut]


class SpecificationRef(BaseModel):
    """What an evaluation was checked against."""

    id: int
    name: str
    version: str
    status: SpecStatus
    feeding_stage: StageRef
    breed_or_strain: str | None
    source_title: str
    source_type: str
    publication_year: int | None
    digestible_basis: str | None


class FeedingStageOut(StageRef):
    sort_order: int
