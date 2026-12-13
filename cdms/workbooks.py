from io import BytesIO
from zipfile import ZipFile, BadZipFile
from xml.etree.ElementTree import ParseError
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from defusedxml.common import DefusedXmlException
from pydantic import ValidationError
from .model import Snapshot

COLUMNS = ("product_id", "revision", "name", "quantity")


class WorkbookError(ValueError):
    pass


def export(rows):
    book = Workbook()
    sheet = book.active
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([row[k] for k in COLUMNS])
        for col in (1, 3):
            sheet.cell(sheet.max_row, col).data_type = "s"
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def parse(data, max_rows):
    try:
        with ZipFile(BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 64 * 1024**2:
                raise WorkbookError("Workbook exceeds expanded size limit")
        book = load_workbook(BytesIO(data), read_only=True, data_only=False)
        try:
            if len(book.worksheets) != 1:
                raise WorkbookError("Expected one worksheet")
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            iterator = sheet.iter_rows()
            if tuple(c.value for c in next(iterator, ())) != COLUMNS:
                raise WorkbookError("Unexpected columns")
            result = []
            for index, cells in enumerate(iterator, 2):
                if index > max_rows + 1:
                    raise WorkbookError("Too many rows")
                values = [c.value for c in cells]
                if all(v is None for v in values):
                    continue
                try:
                    if len(values) > 4 or any(c.data_type in {"f", "e"} for c in cells):
                        raise ValueError("Unexpected column, formula or error")
                    item = Snapshot.model_validate(dict(zip(COLUMNS, values)))
                    result.append((index, item, None))
                except (ValueError, ValidationError) as exc:
                    message = (
                        exc.errors()[0]["msg"]
                        if isinstance(exc, ValidationError)
                        else str(exc)
                    )
                    result.append((index, None, message))
            return result
        finally:
            book.close()
    except WorkbookError:
        raise
    except (
        BadZipFile,
        KeyError,
        ValueError,
        TypeError,
        OSError,
        ParseError,
        InvalidFileException,
        DefusedXmlException,
        SyntaxError,
        IndexError,
    ) as exc:
        raise WorkbookError("Unreadable workbook") from exc
