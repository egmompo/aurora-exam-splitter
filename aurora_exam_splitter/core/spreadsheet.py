"""Format-agnostic spreadsheet reading, shared by roster.py and moodle_map.py.

Supports .ods, .xls, .xlsx and .csv, dispatching on file extension instead of
hardcoding a single engine (DRY: one reader for both the student-order file
and the Moodle export, in whatever format each happens to be).
"""

from pathlib import Path
from typing import Literal

import pandas as pd

_ENGINE_BY_SUFFIX: dict[str, Literal["odf", "openpyxl", "xlrd"]] = {
    ".ods": "odf",
    ".xlsx": "openpyxl",
    ".xls": "xlrd",
}


def read_table(path) -> pd.DataFrame:
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return pd.read_csv(path, header=0)

    engine = _ENGINE_BY_SUFFIX.get(suffix)
    if engine is None:
        raise ValueError(f"Formato de archivo no soportado: '{suffix}'")
    return pd.read_excel(path, engine=engine, header=0)
