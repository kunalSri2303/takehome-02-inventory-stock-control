from typing import List, Literal, Optional

from pydantic import BaseModel


class CsvRowResult(BaseModel):
    row_number: int
    status: Literal["imported", "replayed", "error"]
    identifier: Optional[str] = None
    record_id: Optional[int] = None
    error: Optional[str] = None


class CsvImportReport(BaseModel):
    total_rows: int
    imported_count: int
    replayed_count: int = 0
    failed_count: int
    results: List[CsvRowResult]
