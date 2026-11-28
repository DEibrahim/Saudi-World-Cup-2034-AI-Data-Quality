"""Export the Markdown documentation to Word (.docx) files.

Usage (from repository root):
    python -m scripts.export_docs_to_docx

Output: docs/export/word/*.docx
Mermaid diagrams are exported as monospace source text (Word cannot render them).
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "export" / "word"

DOCUMENTS = (
    "README.md",
    "docs/business-requirements/BRS.md",
    "docs/system-requirements/SRS.md",
    "docs/architecture/ARCHITECTURE.md",
    "docs/architecture/DATABRICKS_DEPLOYMENT.md",
    "docs/data-dictionary/DATA_DICTIONARY.md",
    "docs/data-dictionary/SOURCE_TO_TARGET.md",
    "docs/diagrams/ARCHITECTURE_DIAGRAMS.md",
    "docs/diagrams/ERD.md",
    "dashboards/README.md",
)

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def add_inline(paragraph, text: str) -> None:
    for token in INLINE.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        else:
            paragraph.add_run(token)


def add_table(document, lines: list[str]) -> None:
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in lines
    ]
    rows = [row for row in rows if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in row)]
    if not rows:
        return
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=1, cols=columns)
    table.style = "Table Grid"
    for index, value in enumerate(rows[0]):
        add_inline(table.rows[0].cells[index].paragraphs[0], value)
        for run in table.rows[0].cells[index].paragraphs[0].runs:
            run.bold = True
    for row in rows[1:]:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            add_inline(cells[index].paragraphs[0], value)


def convert(source: Path, target: Path) -> None:
    document = Document()
    document.core_properties.title = source.stem
    lines = source.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("```"):
            index += 1
            code: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            paragraph = document.add_paragraph()
            run = paragraph.add_run("\n".join(code))
            run.font.name = "Consolas"
            run.font.size = Pt(8)
            index += 1
            continue

        if stripped.startswith("|"):
            table_lines: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            add_table(document, table_lines)
            continue

        if not stripped or stripped == "---":
            index += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            document.add_heading(heading.group(2), level=min(len(heading.group(1)), 4))
            index += 1
            continue

        if stripped.startswith("> "):
            paragraph = document.add_paragraph()
            add_inline(paragraph, stripped[2:])
            paragraph.style = "Intense Quote"
            index += 1
            continue

        bullet = re.match(r"^[-*]\s+(.*)$", stripped)
        numbered = re.match(r"^\d+\.\s+(.*)$", stripped)
        if bullet or numbered:
            paragraph = document.add_paragraph(style="List Bullet" if bullet else "List Number")
            add_inline(paragraph, (bullet or numbered).group(1))
            index += 1
            continue

        paragraph = document.add_paragraph()
        add_inline(paragraph, stripped)
        index += 1

    document.save(target)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for relative in DOCUMENTS:
        source = ROOT / relative
        if not source.exists():
            print(f"SKIP missing: {relative}")
            continue
        name = relative.replace("/", "_").replace("\\", "_").replace(".md", ".docx")
        target = OUTPUT / name
        convert(source, target)
        print(f"{relative} -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
