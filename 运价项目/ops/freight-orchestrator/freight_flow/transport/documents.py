"""Deterministic text projection for group-chat spreadsheet attachments."""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


SUPPORTED_DOCUMENT_SUFFIXES = frozenset({'.xlsx', '.xlsm', '.csv', '.tsv', '.pdf'})
MAX_DOCUMENT_ROWS = 5000
MAX_DOCUMENT_COLUMNS = 200
MAX_DOCUMENT_CHARS = 180000
MAX_PDF_PAGES = 100
EXCEL_EPOCH = date(1899, 12, 30)
EXCEL_DATE_FORMAT_IDS = frozenset({*range(14, 23), *range(45, 48)})
XLSX_MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
XLSX_REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def _cell_text(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.isoformat(sep=' ', timespec='seconds')
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _rows_text(sheet, rows):
    lines = [f'工作表: {sheet}']
    columns = set()
    emitted = 0
    for row_number, values in enumerate(rows, 1):
        if row_number > MAX_DOCUMENT_ROWS:
            lines.append(f'[截断：仅保留前 {MAX_DOCUMENT_ROWS} 行]')
            break
        cells = []
        for column, value in enumerate(values[:MAX_DOCUMENT_COLUMNS], 1):
            text = _cell_text(value)
            if text:
                letter = ''
                number = column
                while number:
                    number, remainder = divmod(number - 1, 26)
                    letter = chr(65 + remainder) + letter
                cells.append(f'{letter}{row_number}={text}')
                columns.add(column)
        if cells:
            lines.append(' | '.join(cells))
            emitted += 1
    if not emitted:
        raise ValueError(f'工作表没有可读取内容: {sheet}')
    return '\n'.join(lines), len(columns)


def _xml(zf: ZipFile, name: str):
    try:
        return ElementTree.fromstring(zf.read(name))
    except (KeyError, ElementTree.ParseError) as exc:
        raise ValueError('Excel 群文件结构损坏: ' + name) from exc


def _column_number(reference: str):
    letters = ''.join(character for character in str(reference or '') if character.isalpha()).upper()
    number = 0
    for character in letters:
        number = number * 26 + ord(character) - 64
    if not number or number > MAX_DOCUMENT_COLUMNS:
        return None
    return number


def _shared_strings(zf: ZipFile):
    if 'xl/sharedStrings.xml' not in zf.namelist():
        return []
    root = _xml(zf, 'xl/sharedStrings.xml')
    return [''.join(node.text or '' for node in item.iter() if node.tag.rsplit('}', 1)[-1] == 't')
            for item in root if item.tag.rsplit('}', 1)[-1] == 'si']


def _date_styles(zf: ZipFile):
    if 'xl/styles.xml' not in zf.namelist():
        return set()
    root = _xml(zf, 'xl/styles.xml')
    custom = {}
    cell_xfs = None
    for node in root:
        tag = node.tag.rsplit('}', 1)[-1]
        if tag == 'numFmts':
            for fmt in node:
                custom[int(fmt.get('numFmtId') or -1)] = str(fmt.get('formatCode') or '')
        elif tag == 'cellXfs':
            cell_xfs = node
    if cell_xfs is None:
        return set()
    styles = set()
    for index, xf in enumerate(cell_xfs):
        number_format = int(xf.get('numFmtId') or 0)
        code = custom.get(number_format, '')
        if number_format in EXCEL_DATE_FORMAT_IDS or re.search(r'(?i)(?:^|[^\\])[ymdhs]', code):
            styles.add(index)
    return styles


def _xlsx_cell_value(cell, shared, date_styles):
    kind = str(cell.get('t') or '')
    style_index = int(cell.get('s') or 0)
    if kind == 'inlineStr':
        return ''.join(node.text or '' for node in cell.iter() if node.tag.rsplit('}', 1)[-1] == 't')
    value_node = next((node for node in cell if node.tag.rsplit('}', 1)[-1] == 'v'), None)
    raw = '' if value_node is None else str(value_node.text or '')
    if kind == 's':
        try:
            return shared[int(raw)]
        except (IndexError, ValueError):
            raise ValueError('Excel 共享字符串索引无效')
    if kind in ('str', 'e'):
        return raw
    if kind == 'b':
        return raw == '1'
    if not raw:
        return ''
    try:
        number = float(raw)
    except ValueError:
        return raw
    if style_index in date_styles:
        return datetime(EXCEL_EPOCH.year, EXCEL_EPOCH.month, EXCEL_EPOCH.day) + timedelta(days=number)
    return int(number) if number.is_integer() else number


def _xlsx_rows(zf: ZipFile, worksheet_path: str, shared, date_styles):
    root = _xml(zf, worksheet_path)
    rows = {}
    for row_node in root.iter():
        if row_node.tag.rsplit('}', 1)[-1] != 'row':
            continue
        row_number = int(row_node.get('r') or len(rows) + 1)
        if row_number > MAX_DOCUMENT_ROWS:
            continue
        values = {}
        for cell in row_node:
            if cell.tag.rsplit('}', 1)[-1] != 'c':
                continue
            column = _column_number(cell.get('r'))
            if column is None:
                continue
            values[column] = _xlsx_cell_value(cell, shared, date_styles)
        rows[row_number] = values
    highest = max(rows, default=0)
    for row_number in range(1, highest + 1):
        values = rows.get(row_number, {})
        highest_column = max(values, default=0)
        yield [values.get(column, '') for column in range(1, highest_column + 1)]


def _xlsx_text(path: Path):
    try:
        zf = ZipFile(path)
    except (BadZipFile, OSError) as exc:
        raise ValueError('Excel 群文件不是有效的 XLSX 压缩包') from exc
    with zf:
        workbook = _xml(zf, 'xl/workbook.xml')
        relationships = _xml(zf, 'xl/_rels/workbook.xml.rels')
        targets = {node.get('Id'): node.get('Target') for node in relationships
                   if node.tag.rsplit('}', 1)[-1] == 'Relationship'}
        shared = _shared_strings(zf)
        date_styles = _date_styles(zf)
        sections, metadata = [], []
        for sheet in workbook.iter():
            if sheet.tag.rsplit('}', 1)[-1] != 'sheet':
                continue
            name = str(sheet.get('name') or '')
            state = str(sheet.get('state') or 'visible')
            relationship_id = sheet.get('{%s}id' % XLSX_REL_NS)
            target = str(targets.get(relationship_id) or '').lstrip('/')
            if not target:
                raise ValueError('Excel 工作表关系缺失: ' + name)
            worksheet_path = target if target.startswith('xl/') else 'xl/' + target
            text, column_count = _rows_text(name, _xlsx_rows(zf, worksheet_path, shared, date_styles))
            sections.append(text)
            metadata.append({'name': name, 'state': state, 'shown_columns': column_count})
    return '\n\n'.join(sections), metadata


def _csv_text(path: Path):
    raw = path.read_bytes()
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('CSV 群文件编码无法识别，仅接受 UTF-8 或 GB18030')
    delimiter = '\t' if path.suffix.lower() == '.tsv' else ','
    rows = csv.reader(text.splitlines(), delimiter=delimiter)
    projected, columns = _rows_text(path.stem, rows)
    return projected, [{'name': path.stem, 'state': 'visible', 'shown_columns': columns}]


def _pdf_text(path: Path):
    try:
        import pdfplumber
    except ImportError as exc:
        raise ValueError('缺少 pdfplumber，无法解析 PDF 群文件') from exc
    sections, pages = [], []
    extractable = False
    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages[:MAX_PDF_PAGES], 1):
            lines = [f'PDF 第 {page_number} 页']
            tables = page.extract_tables() or []
            table_count = 0
            for table_index, table in enumerate(tables, 1):
                rows = []
                for row_number, row in enumerate(table, 1):
                    cells = []
                    for column, value in enumerate(row[:MAX_DOCUMENT_COLUMNS], 1):
                        text = _cell_text(value)
                        if text:
                            cells.append(f'C{column}={text}')
                    if cells:
                        rows.append(f'R{row_number}: ' + ' | '.join(cells))
                if rows:
                    table_count += 1
                    extractable = True
                    lines.append(f'表格 {table_index}')
                    lines.extend(rows)
            page_text = page.extract_text(layout=True) or ''
            if page_text.strip():
                extractable = True
                lines.append('页面文本（表头和表外说明；勿重复已在表格中的产品）')
                lines.extend(f'L{number}={line}' for number, line in enumerate(page_text.splitlines(), 1)
                             if line.strip())
            if not page_text.strip() and table_count == 0:
                lines.append('[本页无可提取文本，需要OCR/视觉识别，禁止猜测]')
            pages.append({'page': page_number, 'tables': table_count,
                          'text_chars': len(page_text), 'image_only': not page_text.strip() and table_count == 0})
            sections.append('\n'.join(lines))
    if not extractable:
        raise ValueError('PDF 无可提取文本或表格，需要 OCR/视觉识别')
    return '\n\n'.join(sections), pages


def document_text(path, original_name=''):
    """Return a bounded, coordinate-preserving projection of a table file."""
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_DOCUMENT_SUFFIXES:
        raise ValueError('群文件暂不支持自动解析: ' + (suffix or '无扩展名'))
    if suffix in ('.xlsx', '.xlsm'):
        body, sheets = _xlsx_text(source)
        pages = []
    elif suffix == '.pdf':
        body, pages = _pdf_text(source)
        sheets = []
    else:
        body, sheets = _csv_text(source)
        pages = []
    text = '文件: ' + (original_name or source.name) + '\n' + body
    truncated = len(text) > MAX_DOCUMENT_CHARS
    if truncated:
        text = text[:MAX_DOCUMENT_CHARS] + '\n[截断：文件文本超过安全上限]'
    return {'text': text, 'sheets': sheets, 'pages': pages, 'truncated': truncated,
            'chars': len(text), 'suffix': suffix}
