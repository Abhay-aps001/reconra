from __future__ import annotations

from datetime import date, datetime
from io import BytesIO

from openpyxl import load_workbook  # type: ignore[import-untyped]

from .validation import ImportValidationError, ParsedTable, safe_cell


def inspect_xlsx(filename: str, content: bytes) -> ParsedTable:
    tables = inspect_xlsx_sheets(filename, content)
    if len(tables) != 1:
        raise ImportValidationError("AMBIGUOUS_WORKSHEET")
    return tables[0]


def inspect_xlsx_sheets(filename: str, content: bytes) -> tuple[ParsedTable, ...]:
    """Read every non-empty worksheet as its own source table."""
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_vba=False)
        sheets = [sheet for sheet in workbook.worksheets if sheet.max_row > 1]
        if not sheets:
            raise ImportValidationError("AMBIGUOUS_WORKSHEET")
        rows_by_sheet = [(sheet.title, list(sheet.iter_rows(values_only=True))) for sheet in sheets]
    except ImportValidationError:
        raise
    except Exception as error:
        raise ImportValidationError("MALFORMED_WORKBOOK") from error
    if len(rows_by_sheet) == 1:
        return (_table(filename, rows_by_sheet[0][1]),)
    return tuple(_table(f"{filename} - {title}", rows) for title, rows in rows_by_sheet)


def _table(filename: str, rows: list[tuple[object, ...]]) -> ParsedTable:
    headers = tuple(safe_cell(value).strip() for value in rows[0])
    if not all(headers) or len(set(headers)) != len(headers):
        raise ImportValidationError("MALFORMED_WORKBOOK")
    parsed = tuple(
        {header: _cell(value) for header, value in zip(headers, row, strict=True)}
        for row in rows[1:]
    )
    return ParsedTable(filename, "xlsx", headers, parsed)


def _cell(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return safe_cell(value)
