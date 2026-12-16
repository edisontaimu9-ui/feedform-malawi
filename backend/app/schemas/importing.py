from pydantic import BaseModel


class RowIssue(BaseModel):
    row: int
    column: str | None = None
    issue: str


class ImportResult(BaseModel):
    validate_only: bool
    committed: bool
    rows_total: int
    ingredients_created: int
    ingredients_matched: int
    data_sources_created: int
    values_added: int
    values_selected: int
    values_not_selected: int
    warnings: list[RowIssue]
    errors: list[RowIssue]
