from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path

import pytest
from docx import Document
from PIL import Image

from mapgis_mcp.report_generator import generate_report


def _document_text(document: Document) -> str:
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        parts.extend(cell.text for row in table.rows for cell in row.cells)
    return "\n".join(parts)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_generate_minimal_docx_with_chinese_title_and_sections(tmp_path: Path) -> None:
    image_path = tmp_path / "figure.png"
    Image.new("RGB", (40, 30), "blue").save(image_path)
    output_path = tmp_path / "report.docx"
    sections = [
        {"type": "heading", "text": "工程概况"},
        {"type": "paragraph", "text": "本报告由 MCP 工具自动生成。"},
        {"type": "table", "columns": ["图层", "类型"], "rows": [["等高线40M.WL", "线"]]},
        {"type": "image", "path": str(image_path)},
        {"type": "page_break"},
    ]

    result = generate_report(sections, str(output_path), title="数据处理成果报告")

    assert result["status"] == "success"
    assert output_path.is_file()
    assert result["table_count"] == 1
    assert result["image_count"] == 1
    assert result["file_size"] > 0
    document = Document(output_path)
    assert "数据处理成果报告" in _document_text(document)
    assert len(document.tables[0].rows) == 2


def test_default_chinese_title_has_no_question_mark_runs(tmp_path: Path) -> None:
    output_path = tmp_path / "default-title.docx"

    result = generate_report([{"type": "paragraph", "text": "正文内容"}], str(output_path))

    assert result["status"] == "success"
    text = _document_text(Document(output_path))
    assert "数据处理成果报告" in text
    assert re.search(r"\?{2,}", text) is None


def test_pdf_is_reported_unavailable_without_creating_target(tmp_path: Path) -> None:
    output_path = tmp_path / "report.pdf"

    result = generate_report([], str(output_path), format="pdf")

    assert result["status"] == "failed"
    assert result["error"]["code"] == "ERR_PDF_UNAVAILABLE"
    assert not output_path.exists()


def test_template_placeholders_are_replaced_and_sections_inserted(tmp_path: Path) -> None:
    template_path = tmp_path / "template.docx"
    template = Document()
    template.add_paragraph("{{title}}")
    template.add_paragraph("{{subtitle}}")
    template.add_paragraph("{{sections}}")
    template.save(template_path)
    output_path = tmp_path / "templated.docx"

    result = generate_report(
        [{"type": "heading", "text": "章节内容"}],
        str(output_path),
        title="替换后的标题",
        subtitle="副标题内容",
        template_path=str(template_path),
    )

    assert result["status"] == "success"
    assert result["template_used"] is True
    text = _document_text(Document(output_path))
    assert "替换后的标题" in text
    assert "副标题内容" in text
    assert "章节内容" in text
    assert "{{title}}" not in text
    assert "{{subtitle}}" not in text
    assert "{{sections}}" not in text


@pytest.mark.parametrize(
    ("sections", "filename", "create_existing", "expected_code"),
    [
        ([], "empty.docx", False, "ERR_EMPTY_SECTIONS"),
        ([{"type": "unknown"}], "unknown.docx", False, "ERR_INVALID_SECTION"),
        ([{"type": "table", "columns": ["a", "b"], "rows": [["one"]]}], "table.docx", False, "ERR_INVALID_TABLE"),
        ([{"type": "image", "path": "missing.png"}], "image.docx", False, "ERR_IMAGE_NOT_FOUND"),
        ([{"type": "paragraph", "text": "x"}], "wrong.txt", False, "ERR_INVALID_OUTPUT"),
        ([{"type": "paragraph", "text": "x"}], "exists.docx", True, "ERR_OUTPUT_EXISTS"),
    ],
)
def test_invalid_inputs_fail_without_unexpected_output(
    tmp_path: Path,
    sections: list[dict],
    filename: str,
    create_existing: bool,
    expected_code: str,
) -> None:
    output_path = tmp_path / filename
    if create_existing:
        output_path.write_bytes(b"existing")

    result = generate_report(sections, str(output_path))

    assert result["status"] == "failed"
    assert result["error"]["code"] == expected_code
    if not create_existing:
        assert not output_path.exists()


def test_overwrite_keeps_backup_and_does_not_modify_sources(tmp_path: Path) -> None:
    image_path = tmp_path / "source.png"
    Image.new("RGB", (40, 30), "green").save(image_path)
    template_path = tmp_path / "source-template.docx"
    template = Document()
    template.add_paragraph("{{title}} {{subtitle}} {{sections}}")
    template.save(template_path)
    image_digest = _sha256(image_path)
    template_digest = _sha256(template_path)
    output_path = tmp_path / "existing.docx"
    original_bytes = b"previous output bytes"
    output_path.write_bytes(original_bytes)

    result = generate_report(
        [{"type": "image", "path": str(image_path)}],
        str(output_path),
        title="新报告",
        template_path=str(template_path),
        overwrite=True,
    )

    assert result["status"] == "success"
    assert output_path.is_file()
    assert Path(f"{output_path}.bak").read_bytes() == original_bytes
    assert _sha256(image_path) == image_digest
    assert _sha256(template_path) == template_digest


def test_registered_tool_body_only_delegates_to_execute() -> None:
    server_path = Path(__file__).parents[1] / "src" / "mapgis_mcp" / "server.py"
    source = server_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    tool = next(
        node for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "mapgis_generate_report"
    )
    calls = [node for statement in tool.body for node in ast.walk(statement) if isinstance(node, ast.Call)]
    assert len(calls) == 1
    assert isinstance(calls[0].func, ast.Name)
    assert calls[0].func.id == "execute"
    body = ast.get_source_segment(source, tool)
    assert body is not None
    assert all(token not in body for token in ("gdf", ".geometry", "to_file(", "read_file("))
