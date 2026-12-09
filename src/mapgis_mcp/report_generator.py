from __future__ import annotations

import copy
import math
import os
import shutil
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm

_FONTS = [
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "DengXian",
    "Noto Sans CJK SC",
    "WenQuanYi Zen Hei",
]
_IMAGE_SUFFIXES = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


class _ReportError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _set_run_font(run, font_name: str) -> None:
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.get_or_add_rFonts()
    for key in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        fonts.set(qn(key), font_name)


def _paragraphs(container):
    yield from container.paragraphs
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from _paragraphs(cell)


def _containers(document):
    yield document
    seen = set()
    for section in document.sections:
        for name in (
            "header",
            "first_page_header",
            "even_page_header",
            "footer",
            "first_page_footer",
            "even_page_footer",
        ):
            container = getattr(section, name)
            if not container.is_linked_to_previous and id(container._element) not in seen:
                seen.add(id(container._element))
                yield container


def _validate_sections(sections: list[dict]) -> None:
    if not isinstance(sections, list):
        raise _ReportError("ERR_INVALID_SECTION", "sections must be a list")
    for section in sections:
        if not isinstance(section, dict):
            raise _ReportError("ERR_INVALID_SECTION", "Each section must be a dictionary")
        kind = section.get("type")
        if kind in ("heading", "paragraph"):
            if not isinstance(section.get("text"), str):
                raise _ReportError("ERR_INVALID_SECTION", "Section text must be a string")
            level = section.get("level", 1)
            if kind == "heading" and (type(level) is not int or not 1 <= level <= 9):
                raise _ReportError("ERR_INVALID_SECTION", "Heading level must be 1 through 9")
        elif kind == "table":
            columns, rows = section.get("columns"), section.get("rows")
            if (
                not isinstance(columns, list)
                or not columns
                or not isinstance(rows, list)
                or any(not isinstance(row, list) or len(row) != len(columns) for row in rows)
            ):
                raise _ReportError("ERR_INVALID_TABLE", "Table rows must match columns")
        elif kind == "image":
            path = section.get("path")
            if not isinstance(path, (str, os.PathLike)) or not Path(path).is_file():
                raise _ReportError("ERR_IMAGE_NOT_FOUND", "Image file does not exist")
            if Path(path).suffix.lower() not in _IMAGE_SUFFIXES:
                raise _ReportError("ERR_IMAGE_NOT_SUPPORTED", "Unsupported image suffix")
            width = section.get("width_cm")
            if width is not None and (
                isinstance(width, bool)
                or not isinstance(width, (int, float))
                or not math.isfinite(width)
                or width <= 0
            ):
                raise _ReportError("ERR_INVALID_SECTION", "Image width must be positive and finite")
        elif kind != "page_break":
            raise _ReportError("ERR_INVALID_SECTION", "Unknown section type")


def _append_section(document, section: dict) -> None:
    kind = section["type"]
    if kind == "heading":
        document.add_heading(section["text"], level=section.get("level", 1))
    elif kind == "paragraph":
        document.add_paragraph(section["text"])
    elif kind == "table":
        if section.get("caption"):
            document.add_paragraph(str(section["caption"]))
        table = document.add_table(rows=1, cols=len(section["columns"]))
        for cell, value in zip(table.rows[0].cells, section["columns"]):
            cell.text = str(value)
        for values in section["rows"]:
            for cell, value in zip(table.add_row().cells, values):
                cell.text = str(value)
    elif kind == "image":
        from PIL import Image

        with Image.open(section["path"]) as image:
            stream = BytesIO()
            image.convert("RGBA").save(stream, format="PNG")
        stream.seek(0)
        width = section.get("width_cm")
        document.add_picture(stream, width=Cm(width) if width is not None else None)
        if section.get("caption"):
            document.add_paragraph(str(section["caption"]))
    else:
        document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _render_sections(document, sections: list[dict]) -> None:
    for section in sections:
        _append_section(document, section)


def _insert_sections_after(document, anchor, sections: list[dict]) -> None:
    temporary = Document()
    _render_sections(temporary, sections)
    for element in list(temporary._element.body):
        if not element.tag.endswith("}sectPr"):
            anchor.addnext(element)
            anchor = element


def _font_name(warnings: list[str]) -> str:
    try:
        from matplotlib import font_manager
    except ImportError:
        warnings.append("Font discovery unavailable; using Microsoft YaHei")
        return _FONTS[0]
    available = {entry.name for entry in font_manager.fontManager.ttflist}
    selected = next((name for name in _FONTS if name in available), None)
    if selected is None:
        raise _ReportError("ERR_NO_CJK_FONT", "No supported CJK font is installed")
    return selected


def _apply_fonts(document, font_name: str) -> None:
    for container in _containers(document):
        for paragraph in _paragraphs(container):
            for run in paragraph.runs:
                _set_run_font(run, font_name)


def _temp_path(destination: Path) -> Path:
    fd, name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    return Path(name)


def generate_report(
    sections: list[dict],
    output_path: str,
    title: str = "",
    template_path: str | None = None,
    format: str = "docx",
    overwrite: bool = False,
    subtitle: str = "",
) -> dict:
    result = {
        "status": "failed",
        "output_path": str(output_path),
        "format": format,
        "section_count": 0,
        "image_count": 0,
        "table_count": 0,
        "file_size": 0,
        "template_used": template_path is not None,
        "warnings": [],
        "error": None,
    }
    temporary_files: list[Path] = []
    try:
        if format not in ("docx", "pdf"):
            raise _ReportError("ERR_INVALID_FORMAT", "Format must be docx or pdf")
        if format == "pdf":
            raise _ReportError("ERR_PDF_UNAVAILABLE", "PDF generation is unavailable")
        destination = Path(output_path)
        if destination.suffix.lower() != ".docx" or destination.is_dir():
            raise _ReportError("ERR_INVALID_OUTPUT", "Output suffix must be .docx")
        if not destination.parent.is_dir():
            raise _ReportError("ERR_OUTPUT_DIR_MISSING", "Output directory does not exist")
        if destination.exists() and not overwrite:
            raise _ReportError("ERR_OUTPUT_EXISTS", "Output already exists")
        copied_sections = copy.deepcopy(sections)
        _validate_sections(copied_sections)
        if not copied_sections and template_path is None:
            raise _ReportError("ERR_EMPTY_SECTIONS", "Sections are required without a template")
        if template_path is None:
            document = Document()
        else:
            template = Path(template_path)
            if template.suffix.lower() != ".docx" or not template.is_file():
                raise _ReportError("ERR_TEMPLATE_INVALID", "Template must be an existing .docx file")
            try:
                document = Document(str(template))
            except Exception as exc:
                raise _ReportError("ERR_TEMPLATE_INVALID", str(exc)) from exc
        font_name = _font_name(result["warnings"])
        if template_path is None:
            document.add_heading(title or "数据处理成果报告", level=0)
            if subtitle:
                document.add_paragraph(subtitle)
            _render_sections(document, copied_sections)
        else:
            found = False
            for container in list(_containers(document)):
                for paragraph in list(_paragraphs(container)):
                    combined = "".join(run.text or "" for run in paragraph.runs)
                    if not any(token in combined for token in ("{{title}}", "{{subtitle}}", "{{sections}}")):
                        continue
                    found = True
                    if not paragraph.runs:
                        paragraph.add_run()
                    has_sections = "{{sections}}" in combined
                    paragraph.runs[0].text = (
                        combined.replace("{{title}}", title)
                        .replace("{{subtitle}}", subtitle)
                        .replace("{{sections}}", "")
                    )
                    for run in paragraph.runs[1:]:
                        run.text = ""
                    if has_sections:
                        _insert_sections_after(document, paragraph._element, copied_sections)
            if not found:
                raise _ReportError("ERR_TEMPLATE_NO_PLACEHOLDER", "Template contains no supported placeholder")
        _apply_fonts(document, font_name)
        temporary = _temp_path(destination)
        temporary_files.append(temporary)
        document.save(str(temporary))
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise ValueError("Generated docx archive is corrupt")
        if destination.exists():
            backup = Path(str(destination) + ".bak")
            backup_temp = _temp_path(backup)
            temporary_files.append(backup_temp)
            shutil.copyfile(destination, backup_temp)
            os.replace(backup_temp, backup)
        file_size = temporary.stat().st_size
        os.replace(temporary, destination)
        result.update(
            status="success",
            file_size=file_size,
            section_count=len(copied_sections),
            image_count=sum(item["type"] == "image" for item in copied_sections),
            table_count=sum(item["type"] == "table" for item in copied_sections),
        )
    except _ReportError as exc:
        result["error"] = {"code": exc.code, "message": str(exc)}
    except Exception as exc:
        result["error"] = {"code": "ERR_REPORT_GENERATION", "message": str(exc)}
    finally:
        for path in temporary_files:
            path.unlink(missing_ok=True)
    return result
