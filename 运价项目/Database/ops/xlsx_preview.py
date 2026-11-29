from __future__ import annotations

"""Build a bounded, read-only worksheet preview from an OOXML workbook."""

import posixpath
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

MAX_WORKBOOK_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024
MAX_SHEETS = 12
MAX_ROWS = 300
MAX_COLUMNS = 60
MAX_CELLS = 30_000
MAX_CELL_TEXT = 8_000
MAX_STYLED_POSITIONS = 100_000

CELL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")
THEME_INDEX_ORDER = (
    "lt1", "dk1", "lt2", "dk2", "accent1", "accent2",
    "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink",
)
INDEXED_COLORS = (
    "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF",
    "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF",
    "800000", "008000", "000080", "808000", "800080", "008080", "C0C0C0", "808080",
    "9999FF", "993366", "FFFFCC", "CCFFFF", "660066", "FF8080", "0066CC", "CCCCFF",
    "000080", "FF00FF", "FFFF00", "00FFFF", "800080", "800000", "008080", "0000FF",
    "00CCFF", "CCFFFF", "CCFFCC", "FFFF99", "99CCFF", "FF99CC", "CC99FF", "FFCC99",
    "3366FF", "33CCCC", "99CC00", "FFCC00", "FF9900", "FF6600", "666699", "969696",
    "003366", "339966", "003300", "333300", "993300", "993366", "333399", "333333",
)
BORDER_STYLES = {
    "hair": "1px solid", "thin": "1px solid", "medium": "2px solid",
    "thick": "3px solid", "double": "3px double", "dotted": "1px dotted",
    "dashed": "1px dashed", "dashDot": "1px dashed", "dashDotDot": "1px dashed",
    "mediumDashed": "2px dashed", "mediumDashDot": "2px dashed",
    "mediumDashDotDot": "2px dashed", "slantDashDot": "2px dashed",
}


class XlsxPreviewError(ValueError):
    pass


def _q(name: str) -> str:
    return f"{{{MAIN_NS}}}{name}"


def _is_true(value: Any) -> bool:
    return str(value or "").casefold() in {"1", "true", "on", "yes"}


def _column_number(label: str) -> int:
    number = 0
    for char in label:
        number = number * 26 + ord(char) - 64
    return number


def _column_label(number: int) -> str:
    label = ""
    while number > 0:
        number, remainder = divmod(number - 1, 26)
        label = chr(65 + remainder) + label
    return label


def _cell_position(reference: str) -> tuple[int, int]:
    match = CELL_REF_RE.match(str(reference or ""))
    if not match:
        raise ValueError("invalid cell reference")
    return int(match.group(2)), _column_number(match.group(1))


def _normalise_hex(value: str | None) -> str | None:
    text = str(value or "").strip().lstrip("#")
    if len(text) == 8:
        text = text[-6:]
    return f"#{text.upper()}" if re.fullmatch(r"[0-9A-Fa-f]{6}", text) else None


def _apply_tint(hex_color: str, tint: str | None) -> str:
    try:
        amount = max(-1.0, min(1.0, float(tint or 0)))
    except (TypeError, ValueError):
        return hex_color
    channels = [int(hex_color[index:index + 2], 16) for index in (1, 3, 5)]
    if amount < 0:
        channels = [round(channel * (1 + amount)) for channel in channels]
    else:
        channels = [round(channel + (255 - channel) * amount) for channel in channels]
    return "#" + "".join(f"{max(0, min(255, channel)):02X}" for channel in channels)


def _theme_colors(archive: ZipFile) -> list[str]:
    fallback = ["#FFFFFF", "#000000", "#E7E6E6", "#44546A", "#4472C4", "#ED7D31",
                "#A5A5A5", "#FFC000", "#5B9BD5", "#70AD47", "#0563C1", "#954F72"]
    if "xl/theme/theme1.xml" not in archive.namelist():
        return fallback
    try:
        root = ET.fromstring(archive.read("xl/theme/theme1.xml"))
    except (ET.ParseError, KeyError):
        return fallback
    scheme = root.find(f".//{{{DRAWING_NS}}}clrScheme")
    if scheme is None:
        return fallback
    by_name: dict[str, str] = {}
    for child in list(scheme):
        colour = next(iter(child), None)
        if colour is None:
            continue
        name = child.tag.rsplit("}", 1)[-1]
        by_name[name] = _normalise_hex(colour.get("val")) or _normalise_hex(colour.get("lastClr")) or "#000000"
    return [by_name.get(name, fallback[index]) for index, name in enumerate(THEME_INDEX_ORDER)]


def _colour(node: ET.Element | None, themes: list[str], default: str | None = None) -> str | None:
    if node is None:
        return default
    if _is_true(node.get("auto")):
        return default or "#000000"
    rgb = _normalise_hex(node.get("rgb"))
    if rgb:
        return _apply_tint(rgb, node.get("tint"))
    try:
        indexed = int(node.get("indexed", ""))
        if 0 <= indexed < len(INDEXED_COLORS):
            return _apply_tint("#" + INDEXED_COLORS[indexed], node.get("tint"))
    except ValueError:
        pass
    try:
        theme = int(node.get("theme", ""))
        if 0 <= theme < len(themes):
            return _apply_tint(themes[theme], node.get("tint"))
    except ValueError:
        pass
    return default


def _style_value(node: ET.Element, name: str) -> str | None:
    child = node.find(_q(name))
    return None if child is None else child.get("val")


def _style_flag(node: ET.Element, name: str) -> bool:
    child = node.find(_q(name))
    if child is None:
        return False
    return True if child.get("val") is None else _is_true(child.get("val"))


def _style_underline(node: ET.Element) -> str | None:
    child = node.find(_q("u"))
    if child is None:
        return None
    return child.get("val") or "single"


def _read_styles(archive: ZipFile, themes: list[str]) -> tuple[list[str], dict[int, str]]:
    if "xl/styles.xml" not in archive.namelist():
        return ["0"], {0: ""}
    root = ET.fromstring(archive.read("xl/styles.xml"))
    fonts: list[dict[str, Any]] = []
    for font in root.findall(f"{_q('fonts')}/{_q('font')}"):
        fonts.append({
            "name": _style_value(font, "name"),
            "size": _style_value(font, "sz"),
            "bold": _style_flag(font, "b"),
            "italic": _style_flag(font, "i"),
            "underline": _style_underline(font),
            "strike": _style_flag(font, "strike"),
            "color": _colour(font.find(_q("color")), themes),
        })
    fills: list[str | None] = []
    for fill in root.findall(f"{_q('fills')}/{_q('fill')}"):
        pattern = fill.find(_q("patternFill"))
        fill_type = pattern.get("patternType") if pattern is not None else None
        fill_colour = _colour(pattern.find(_q("fgColor")), themes) if pattern is not None else None
        fills.append(fill_colour if fill_type == "solid" else None)
    borders: list[dict[str, tuple[str, str] | None]] = []
    for border in root.findall(f"{_q('borders')}/{_q('border')}"):
        sides: dict[str, tuple[str, str] | None] = {}
        for side_name in ("left", "right", "top", "bottom"):
            side = border.find(_q(side_name))
            line = side.get("style") if side is not None else None
            colour = _colour(side.find(_q("color")), themes, "#000000") if side is not None else "#000000"
            sides[side_name] = (BORDER_STYLES[line], colour or "#000000") if line in BORDER_STYLES else None
        borders.append(sides)
    number_formats = {
        item.get("numFmtId"): item.get("formatCode")
        for item in root.findall(f"{_q('numFmts')}/{_q('numFmt')}")
    }
    xf_nodes = root.findall(f"{_q('cellXfs')}/{_q('xf')}")
    value_formats: list[str] = []
    css_by_id: dict[int, str] = {}
    for style_id, xf in enumerate(xf_nodes):
        font_id = int(xf.get("fontId") or 0)
        fill_id = int(xf.get("fillId") or 0)
        border_id = int(xf.get("borderId") or 0)
        font = fonts[font_id] if 0 <= font_id < len(fonts) else {}
        fill = fills[fill_id] if 0 <= fill_id < len(fills) else None
        border = borders[border_id] if 0 <= border_id < len(borders) else {}
        declarations: list[str] = []
        family = str(font.get("name") or "").replace("'", "").strip()
        if family:
            declarations.append(f"font-family:'{family}',sans-serif")
        try:
            size = float(font.get("size") or 0)
            if size > 0:
                declarations.append(f"font-size:{size:g}pt")
        except ValueError:
            pass
        if font.get("bold"):
            declarations.append("font-weight:700")
        if font.get("italic"):
            declarations.append("font-style:italic")
        decorations: list[str] = []
        if font.get("underline") not in (None, "", "none"):
            decorations.append("underline")
        if font.get("strike"):
            decorations.append("line-through")
        if decorations:
            declarations.append("text-decoration:" + " ".join(decorations))
        if font.get("color"):
            declarations.append(f"color:{font['color']}")
        if fill:
            declarations.append(f"background-color:{fill}")
        for side_name, side_style in border.items():
            if side_style:
                declarations.append(f"border-{side_name}:{side_style[0]} {side_style[1]}")
        alignment = xf.find(_q("alignment"))
        if alignment is not None:
            horizontal = alignment.get("horizontal")
            vertical = alignment.get("vertical")
            if horizontal:
                declarations.append(f"text-align:{'left' if horizontal == 'general' else horizontal}")
            if vertical:
                declarations.append(f"vertical-align:{vertical}")
            if _is_true(alignment.get("wrapText")):
                declarations.append("white-space:pre-wrap;word-break:break-word")
            try:
                indent = int(alignment.get("indent") or 0)
                if indent > 0:
                    declarations.append(f"padding-left:{3 + indent * 9}px")
            except ValueError:
                pass
        css_by_id[style_id] = ";".join(declarations)
        value_formats.append(number_formats.get(xf.get("numFmtId"), xf.get("numFmtId") or "0"))
    if not css_by_id:
        css_by_id[0] = ""
        value_formats.append("0")
    return value_formats, css_by_id


def _shared_strings(archive: ZipFile) -> list[str]:
    try:
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    return [
        "".join(node.text or "" for node in item.findall(f".//{_q('t')}"))
        for item in root.findall(_q("si"))
    ]


def _sheet_targets(archive: ZipFile) -> list[tuple[str, str]]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {
        rel.get("Id"): rel.get("Target")
        for rel in relationships.findall(f"{{{PKG_REL_NS}}}Relationship")
    }
    result: list[tuple[str, str]] = []
    for sheet in workbook.findall(f".//{_q('sheet')}"):
        target = targets.get(sheet.get(f"{{{REL_NS}}}id"))
        if not target:
            continue
        target = target.lstrip("/")
        path = target if target.startswith("xl/") else posixpath.normpath(posixpath.join("xl", target))
        result.append((sheet.get("name") or posixpath.basename(path), path))
    return result[:MAX_SHEETS]


def _format_number(value: str, format_code: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    stripped = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", format_code or "")
    is_date = bool(re.search(r"[ymdhs]", stripped, re.IGNORECASE)) and not re.search(r"[#0]", stripped)
    if is_date:
        try:
            moment = datetime(1899, 12, 30) + timedelta(days=number)
            if re.search(r"[hs]", stripped, re.IGNORECASE):
                if re.search(r"m/d|d-m|y", stripped, re.IGNORECASE):
                    return moment.strftime("%Y/%m/%d %H:%M")
                return moment.strftime("%H:%M")
            return moment.strftime("%Y/%m/%d")
        except (OverflowError, ValueError):
            return value
    if "%" in stripped:
        decimal_part = stripped.split(".", 1)[1].split("%", 1)[0] if "." in stripped else ""
        return f"{number * 100:.{len(decimal_part)}f}%"
    decimal_part = stripped.rsplit(".", 1)[1] if "." in stripped else ""
    match = re.match(r"([0#]+)", decimal_part)
    decimals = len(match.group(1)) if match else 0
    text = f"{number:,.{decimals}f}" if "," in stripped else f"{number:.{decimals}f}"
    return text[:-2] if decimals == 0 and text.endswith(".0") else text


def _cell_text(cell: ET.Element, shared: list[str], format_code: str) -> str:
    cell_type = cell.get("t") or ""
    value_node = cell.find(_q("v"))
    if cell_type == "inlineStr":
        inline = cell.find(_q("is"))
        text = "".join(node.text or "" for node in inline.findall(f".//{_q('t')}")) if inline is not None else ""
        return text[:MAX_CELL_TEXT]
    if value_node is None:
        formula = cell.find(_q("f"))
        return (("=" + (formula.text or "")) if formula is not None else "")[:MAX_CELL_TEXT]
    value = value_node.text or ""
    if cell_type == "s":
        try:
            return shared[int(value)][:MAX_CELL_TEXT]
        except (IndexError, ValueError):
            return ""
    if cell_type == "b":
        return "TRUE" if value == "1" else "FALSE"
    if cell_type in {"str", "e", "d"}:
        return value[:MAX_CELL_TEXT]
    return _format_number(value, format_code)[:MAX_CELL_TEXT]


def _parse_sheet(
    archive: ZipFile,
    name: str,
    target: str,
    shared: list[str],
    number_formats: list[str],
) -> dict[str, Any] | None:
    root = ET.fromstring(archive.read(target))
    cells_by_position: dict[tuple[int, int], ET.Element] = {}
    content_positions: list[tuple[int, int]] = []
    cell_nodes = root.findall(f".//{_q('sheetData')}/{_q('row')}/{_q('c')}")
    for position, cell in enumerate(cell_nodes):
        if position >= MAX_STYLED_POSITIONS:
            break
        try:
            row, col = _cell_position(cell.get("r") or "")
        except ValueError:
            continue
        cells_by_position[(row, col)] = cell
        if any(cell.find(_q(tag)) is not None for tag in ("v", "is", "f")):
            content_positions.append((row, col))
    if not content_positions:
        return None
    full_max_row = max(row for row, _ in content_positions)
    full_max_col = max(col for _, col in content_positions)
    max_row = min(full_max_row, MAX_ROWS)
    max_col = min(full_max_col, MAX_COLUMNS)
    if max_row * max_col > MAX_CELLS:
        max_col = max(1, min(max_col, MAX_CELLS // max_row))
    truncated = full_max_row > max_row or full_max_col > max_col

    column_widths: dict[int, float] = {}
    hidden_columns: set[int] = set()
    columns_node = root.find(_q("cols"))
    if columns_node is not None:
        for item in columns_node.findall(_q("col")):
            try:
                start = int(item.get("min") or 0)
                end = min(int(item.get("max") or start), MAX_COLUMNS)
                width = float(item.get("width") or 8.43)
            except ValueError:
                continue
            for column in range(max(1, start), end + 1):
                column_widths[column] = width
                if _is_true(item.get("hidden")):
                    hidden_columns.add(column)

    row_nodes = {
        int(row.get("r")): row
        for row in root.findall(f".//{_q('sheetData')}/{_q('row')}")
        if str(row.get("r") or "").isdigit()
    }
    hidden_rows = {number for number, node in row_nodes.items() if _is_true(node.get("hidden"))}
    merges: list[dict[str, int]] = []
    covered: set[tuple[int, int]] = set()
    for merge in root.findall(f".//{_q('mergeCells')}/{_q('mergeCell')}"):
        reference = str(merge.get("ref") or "")
        if ":" not in reference:
            continue
        try:
            start_row, start_col = _cell_position(reference.split(":", 1)[0])
            end_row, end_col = _cell_position(reference.split(":", 1)[1])
        except ValueError:
            continue
        if start_row > max_row or start_col > max_col:
            continue
        end_row = min(end_row, max_row)
        end_col = min(end_col, max_col)
        if end_row < start_row or end_col < start_col:
            continue
        merges.append({"r": start_row, "c": start_col,
                       "rs": end_row - start_row + 1, "cs": end_col - start_col + 1})
        for row_number in range(start_row, end_row + 1):
            for column in range(start_col, end_col + 1):
                if (row_number, column) != (start_row, start_col):
                    covered.add((row_number, column))
    merge_at = {(item["r"], item["c"]): item for item in merges}

    used_style_ids: set[int] = set()
    rows: list[dict[str, Any]] = []
    for row_number in range(1, max_row + 1):
        cells: list[dict[str, Any]] = []
        for column in range(1, max_col + 1):
            if (row_number, column) in covered:
                continue
            cell = cells_by_position.get((row_number, column))
            try:
                style_id = int(cell.get("s") or 0) if cell is not None else 0
            except ValueError:
                style_id = 0
            format_code = number_formats[style_id] if 0 <= style_id < len(number_formats) else "0"
            value = _cell_text(cell, shared, format_code) if cell is not None else ""
            merge = merge_at.get((row_number, column))
            item: dict[str, Any] = {"r": row_number, "c": column}
            if value:
                item["v"] = value
            if style_id:
                item["s"] = style_id
                used_style_ids.add(style_id)
            if merge:
                if merge["rs"] > 1:
                    item["rs"] = merge["rs"]
                if merge["cs"] > 1:
                    item["cs"] = merge["cs"]
            cells.append(item)
        row_height = None
        if row_number in row_nodes:
            try:
                row_height = float(row_nodes[row_number].get("ht") or 0)
            except ValueError:
                pass
        rows.append({
            "r": row_number,
            "h": round(row_height * 4 / 3, 1) if row_height and row_height > 0 else None,
            "hidden": row_number in hidden_rows,
            "cells": cells,
        })
    columns = [{
        "c": column,
        "label": _column_label(column),
        "w": max(28, min(600, round(column_widths.get(column, 8.43) * 7 + 5))),
        "hidden": column in hidden_columns,
    } for column in range(1, max_col + 1)]
    return {
        "name": name,
        "max_row": max_row,
        "max_col": max_col,
        "columns": columns,
        "rows": rows,
        "merges": len(merges),
        "truncated": truncated,
        "used_style_ids": sorted(used_style_ids),
    }


def build_xlsx_preview(path: str | Path) -> dict[str, Any]:
    """Return a deterministic worksheet model without exposing the source path."""
    source = Path(path)
    if not source.is_file():
        raise XlsxPreviewError("源文件不存在")
    if source.stat().st_size > MAX_WORKBOOK_BYTES:
        raise XlsxPreviewError("源文件过大，暂不预览")
    try:
        with ZipFile(source) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise XlsxPreviewError("工作表解压后过大，暂不预览")
            themes = _theme_colors(archive)
            number_formats, css_by_id = _read_styles(archive, themes)
            shared = _shared_strings(archive)
            sheets = [
                sheet for sheet_name, target in _sheet_targets(archive)
                if (sheet := _parse_sheet(archive, sheet_name, target, shared, number_formats)) is not None
            ]
    except (BadZipFile, KeyError, ET.ParseError, OSError) as error:
        raise XlsxPreviewError("文件不是可读取的 Excel 工作簿") from error
    used_style_ids = {style_id for sheet in sheets for style_id in sheet.pop("used_style_ids")}
    styles = {str(style_id): css_by_id.get(style_id, "") for style_id in sorted(used_style_ids)}
    return {
        "sheets": sheets,
        "styles": styles,
        "truncated": any(sheet["truncated"] for sheet in sheets),
    }
