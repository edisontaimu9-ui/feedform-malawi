"""Shared by the export endpoints of Phase 9E: a CSV or Excel body as a download."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import Query, Response

ExportFormat = Annotated[Literal["csv", "xlsx"], Query(alias="format")]

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPORT_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {
        "content": {"text/csv": {}, XLSX: {}},
        "description": "The result as a CSV file or an Excel workbook",
    }
}


def export_response(
    export_format: Literal["csv", "xlsx"],
    csv_builder: Callable[[], str],
    xlsx_builder: Callable[[], bytes],
    stem: str,
) -> Response:
    """The file for the format asked for. Only that format is built."""
    content: str | bytes
    if export_format == "csv":
        content, media_type = csv_builder(), "text/csv; charset=utf-8"
    else:
        content, media_type = xlsx_builder(), XLSX
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{stem}.{export_format}"',
            "Cache-Control": "no-store",
        },
    )
