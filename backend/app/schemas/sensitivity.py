from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

from app.domain.optimisation import OptimisationResult
from app.domain.sensitivity import MixComparison
from app.schemas.calculation import TargetIn
from app.schemas.common import Code, DbId
from app.schemas.formulation import Text
from app.schemas.optimisation import OptimiseIngredient, OptimiseRequest, RunNutrient
from app.schemas.specification import SpecificationRef


# A change in percent: +20 is a rise of 20%, -10 a fall of 10%. A price cannot fall by 100% or more.
def _not_a_flag(value: object) -> object:
    """true and false are not numbers here (otherwise true would silently mean +1%)."""
    if isinstance(value, bool):
        raise ValueError("Must be a number, not true or false")
    return value


ChangePct = Annotated[
    float, BeforeValidator(_not_a_flag), Field(gt=-100, le=1000, allow_inf_nan=False)
]


def _distinct(values: list[int], what: str) -> list[int]:
    if len(set(values)) != len(values):
        raise ValueError(f"Each {what} can appear only once")
    return values


class PriceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient_id: DbId
    change_pct: ChangePct


class SensitivityScenario(BaseModel):
    """The base problem with some inputs changed. At least one change is required."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[Text, Field(min_length=1, max_length=100)]
    # Applied to the price in use (with transport when transport is included).
    price_changes: Annotated[list[PriceChange], Field(max_length=50)] = Field(default_factory=list)
    # Ingredients that cannot be used in this scenario.
    unavailable_ingredient_ids: Annotated[list[DbId], Field(max_length=50)] = Field(
        default_factory=list
    )
    # Extra candidate ingredients, with the same optional limits as in an optimiser run.
    added_ingredients: Annotated[list[OptimiseIngredient], Field(max_length=20)] = Field(
        default_factory=list
    )
    # Overrides whether prices include transport. Suppliers are chosen again under it.
    include_transport: bool | None = None
    # Changes every ingredient's transport cost per kg. Needs transport to be included.
    transport_change_pct: ChangePct | None = None
    # Replaces both limits of each nutrient named (a limit left out is removed).
    target_changes: Annotated[dict[Code, TargetIn], Field(max_length=60)] = Field(
        default_factory=dict
    )

    @field_validator("unavailable_ingredient_ids")
    @classmethod
    def _unavailable_distinct(cls, value: list[int]) -> list[int]:
        return _distinct(value, "unavailable ingredient")

    @field_validator("target_changes")
    @classmethod
    def _limits_given(cls, value: dict[str, TargetIn]) -> dict[str, TargetIn]:
        for code, target in value.items():
            if target.minimum is None and target.maximum is None:
                raise ValueError(f"{code} needs a minimum, a maximum or both")
        return value

    @model_validator(mode="after")
    def _distinct_and_not_empty(self) -> Self:
        _distinct([c.ingredient_id for c in self.price_changes], "price change ingredient")
        _distinct([a.ingredient_id for a in self.added_ingredients], "added ingredient")
        if not (
            self.price_changes
            or self.unavailable_ingredient_ids
            or self.added_ingredients
            or self.include_transport is not None
            or self.transport_change_pct is not None
            or self.target_changes
        ):
            raise ValueError("A scenario must change at least one thing")
        return self


class SensitivityRequest(BaseModel):
    """Either a full optimiser request (`base`) or the id of an earlier run (`run_id`)."""

    model_config = ConfigDict(extra="forbid")

    base: OptimiseRequest | None = None
    run_id: DbId | None = None
    scenarios: Annotated[list[SensitivityScenario], Field(min_length=1, max_length=20)]

    @model_validator(mode="after")
    def _one_base(self) -> Self:
        if (self.base is None) == (self.run_id is None):
            raise ValueError("Give either base or run_id, not both and not neither")
        names = [s.name.casefold() for s in self.scenarios]
        if len(set(names)) != len(names):
            raise ValueError("Scenario names must be different from each other")
        return self


class ScenarioOutcome(BaseModel):
    name: str
    # The changes made, as plain sentences.
    changes: list[str]
    # Warnings that apply to this scenario and not to the base.
    warnings: list[str]
    result: OptimisationResult
    # Only when both this scenario and the base gave an optimal formulation.
    comparison: MixComparison | None
    not_compared_reason: str | None


class SensitivityResponse(BaseModel):
    run_id: int | None
    price_date: date
    currency: str
    include_transport: bool
    specification: SpecificationRef | None
    nutrients: list[RunNutrient]
    base: ScenarioOutcome
    scenarios: list[ScenarioOutcome]
    warnings: list[str]
    notes: list[str]
    notice: str
