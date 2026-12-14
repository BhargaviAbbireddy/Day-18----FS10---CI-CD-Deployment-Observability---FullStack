"""Generate comprehensive bordered Day 18 (FS10) DOCX report with Day 9 styling and screenshots."""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ROOT / "screenshots"
EVIDENCE_FILE = ROOT / "scripts" / "evidence_metrics.json"
OUT_DOCX = ROOT / "Day_18_FS10_CICD_Deployment_Observability.docx"
GIT_REPO_URL = (
    "https://github.com/BhargaviAbbireddy/"
    "Day-18----FS10---CI-CD-Deployment-Observability---FullStack"
)

ACCENT_HEX = "1B4F72"
ACCENT_RGB = RGBColor(0x1B, 0x4F, 0x72)
DARK_RGB = RGBColor(0x1E, 0x29, 0x3B)
MUTED_RGB = RGBColor(0x47, 0x55, 0x69)
ALT_ROW_HEX = "EBF3FA"
CODE_BG_HEX = "F1F5F9"


def add_page_border(section, color_hex: str = ACCENT_HEX) -> None:
    """Apply a clean single-line border around every page in the section."""
    sect_pr = section._sectPr
    existing = sect_pr.find(qn("w:pgBorders"))
    if existing is not None:
        sect_pr.remove(existing)

    pg_borders = OxmlElement("w:pgBorders")
    pg_borders.set(qn("w:offsetFrom"), "page")
    for side in ("top", "left", "bottom", "right"):
        border = OxmlElement(f"w:{side}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "12")
        border.set(qn("w:space"), "22")
        border.set(qn("w:color"), color_hex)
        pg_borders.append(border)

    pg_mar = sect_pr.find(qn("w:pgMar"))
    if pg_mar is not None:
        pg_mar.addnext(pg_borders)
    else:
        sect_pr.append(pg_borders)


def add_paragraph_bottom_border(paragraph, color_hex: str = ACCENT_HEX, size: str = "12") -> None:
    """Add a bottom accent rule under a heading or title paragraph."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{size}" w:space="6" w:color="{color_hex}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)


def set_cell_shading(cell, fill_hex: str) -> None:
    """Set background shading on a Word table cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 110, right: int = 110) -> None:
    """Set comfortable cell padding (dxa)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tc_pr.append(mar)


def style_table(table, col_widths: list[float]) -> None:
    """Style table with Day 9 PDF aesthetic: accent top/bottom borders and alternating light rows."""
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = table._tbl.tblPr
    borders_xml = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="10" w:space="0" w:color="{ACCENT_HEX}"/>'
        f'<w:bottom w:val="single" w:sz="10" w:space="0" w:color="{ACCENT_HEX}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders_xml)

    for r_idx, row in enumerate(table.rows):
        tr_pr = row._tr.get_or_add_trPr()
        tr_pr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        if r_idx == 0:
            tr_pr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
        for c_idx, cell in enumerate(row.cells):
            cell.width = Inches(col_widths[c_idx])
            set_cell_margins(cell)
            if r_idx == 0:
                set_cell_shading(cell, "FFFFFF")
            elif r_idx % 2 == 1:
                set_cell_shading(cell, ALT_ROW_HEX)
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(2)
                for run in p.runs:
                    run.font.name = "Calibri"
                    run.font.size = Pt(9.2)
                    if r_idx == 0:
                        run.bold = True
                        run.font.color.rgb = ACCENT_RGB
                    else:
                        run.font.color.rgb = DARK_RGB


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float]) -> None:
    """Create and populate a formatted table."""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    for c_idx, text in enumerate(headers):
        table.rows[0].cells[c_idx].text = text
    for r_idx, row_vals in enumerate(rows, start=1):
        for c_idx, text in enumerate(row_vals):
            table.rows[r_idx].cells[c_idx].text = text
    style_table(table, widths)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    """Add a styled section or sub-section heading."""
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(text)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(13)
        run.font.color.rgb = ACCENT_RGB
    else:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(text)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(11)
        run.font.color.rgb = ACCENT_RGB


def add_body(doc: Document, text: str, bold_prefix: str = "", space_after: float = 5) -> None:
    """Add body paragraph with optional bold prefix."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.name = "Calibri"
        r_pre.font.size = Pt(10)
        r_pre.font.color.rgb = DARK_RGB
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10)
    r.font.color.rgb = DARK_RGB


def add_bullet(doc: Document, text: str, bold_prefix: str = "") -> None:
    """Add a compact bullet item."""
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.12
    if bold_prefix:
        rp = p.add_run(bold_prefix)
        rp.bold = True
        rp.font.name = "Calibri"
        rp.font.size = Pt(10)
        rp.font.color.rgb = DARK_RGB
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10)
    r.font.color.rgb = DARK_RGB


def add_code_block(doc: Document, code: str) -> None:
    """Add a shaded monospace code block."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.left_indent = Inches(0.1)
    p.paragraph_format.right_indent = Inches(0.1)
    p.paragraph_format.keep_together = True

    p_pr = p._p.get_or_add_pPr()
    p_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{CODE_BG_HEX}"/>'))
    p_pr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="18" w:space="8" w:color="{ACCENT_HEX}"/>'
            f"</w:pBdr>"
        )
    )
    run = p.add_run(code.strip("\n"))
    run.font.name = "Consolas"
    run.font.size = Pt(8.3)
    run.font.color.rgb = DARK_RGB


def add_callout_box(doc: Document, title: str, text: str) -> None:
    """Add an accented callout summary box."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.left_indent = Inches(0.1)
    p.paragraph_format.right_indent = Inches(0.1)
    p.paragraph_format.keep_together = True

    p_pr = p._p.get_or_add_pPr()
    p_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{ALT_ROW_HEX}"/>'))
    p_pr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="18" w:space="8" w:color="{ACCENT_HEX}"/>'
            f"</w:pBdr>"
        )
    )
    rt = p.add_run(f"{title}: ")
    rt.bold = True
    rt.font.name = "Calibri"
    rt.font.size = Pt(9.8)
    rt.font.color.rgb = ACCENT_RGB

    rb = p.add_run(text)
    rb.font.name = "Calibri"
    rb.font.size = Pt(9.8)
    rb.font.color.rgb = DARK_RGB


def add_figure(doc: Document, image_name: str, caption: str, width_in: float = 6.35) -> None:
    """Embed a screenshot PNG with italic figure caption."""
    img_path = SCREENSHOTS_DIR / image_name
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(4)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(7)
    r_cap = p_cap.add_run(caption)
    r_cap.italic = True
    r_cap.font.name = "Calibri"
    r_cap.font.size = Pt(9)
    r_cap.font.color.rgb = MUTED_RGB


def add_hyperlink(
    paragraph,
    url: str,
    text: str,
    font_name: str = "Calibri",
    font_size: float = 10,
    color_hex: str = "0563C1",
) -> None:
    """Append a clickable external hyperlink run to a Word paragraph."""
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")

    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), font_name)
    r_fonts.set(qn("w:hAnsi"), font_name)
    r_pr.append(r_fonts)

    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(font_size * 2)))
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), str(int(font_size * 2)))
    r_pr.append(sz)
    r_pr.append(sz_cs)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), color_hex)
    r_pr.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    r_pr.append(underline)

    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)

    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_footer(section) -> None:
    """Add footer matching 'Day 18 • FS10 | Page <PAGE>'."""
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r1 = p.add_run("Day 18 • FS10  |  Page ")
    r1.font.name = "Calibri"
    r1.font.size = Pt(9)
    r1.font.color.rgb = MUTED_RGB

    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    r_pg = p.add_run()
    r_pg.font.name = "Calibri"
    r_pg.font.size = Pt(9)
    r_pg.font.color.rgb = MUTED_RGB
    r_pg._r.append(fld_begin)
    r_pg._r.append(instr)
    r_pg._r.append(fld_sep)
    r_pg._r.append(fld_end)


def build_document() -> None:
    """Build the comprehensive bordered Day 18 DOCX report."""
    evidence = json.loads(EVIDENCE_FILE.read_text(encoding="utf-8"))
    summary = evidence["summary"]
    first_triage = evidence["first_triage"]
    prom_text = evidence["prometheus_metrics"].strip()

    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.82)
    section.right_margin = Inches(0.82)

    add_page_border(section)
    add_footer(section)

    # Title block matching Day 9 PDF
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run("Day 18 – CI/CD, Deployment & Observability")
    r_title.bold = True
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(21)
    r_title.font.color.rgb = ACCENT_RGB
    add_paragraph_bottom_border(p_title)

    p_sub1 = doc.add_paragraph()
    p_sub1.paragraph_format.space_before = Pt(4)
    p_sub1.paragraph_format.space_after = Pt(1)
    r_s1 = p_sub1.add_run("FS10")
    r_s1.font.name = "Calibri"
    r_s1.font.size = Pt(10.5)
    r_s1.font.color.rgb = MUTED_RGB

    p_sub2 = doc.add_paragraph()
    p_sub2.paragraph_format.space_before = Pt(0)
    p_sub2.paragraph_format.space_after = Pt(2)
    r_s2 = p_sub2.add_run("Week 4 • Full Stack specialization")
    r_s2.font.name = "Calibri"
    r_s2.font.size = Pt(10)
    r_s2.font.color.rgb = MUTED_RGB

    p_repo = doc.add_paragraph()
    p_repo.paragraph_format.space_before = Pt(0)
    p_repo.paragraph_format.space_after = Pt(8)
    r_repo_lbl = p_repo.add_run("Git Repository : ")
    r_repo_lbl.bold = True
    r_repo_lbl.font.name = "Calibri"
    r_repo_lbl.font.size = Pt(10)
    r_repo_lbl.font.color.rgb = DARK_RGB
    add_hyperlink(p_repo, GIT_REPO_URL, GIT_REPO_URL, font_size=10)

    # -------------------------------------------------------------------------
    # Section 1: My learning objective & Day 18 curriculum plan
    # -------------------------------------------------------------------------
    add_heading(doc, "1. My learning objective & Day 18 architecture", level=1)
    add_body(
        doc,
        "My goal for Day 18 (FS10) was to bridge the gap between a locally working AI-enabled application and a "
        "shippable, repeatable, observable production system. Across this module I automated linting, unit/integration "
        "tests, and container image builds with GitHub Actions; containerized the FastAPI backend and React/Vite "
        "frontend using multi-stage Dockerfiles orchestrated by Docker Compose and PostgreSQL 16; enforced strict "
        "startup environment validation and a dependency-aware /health readiness endpoint; and added structured JSON "
        "logging, Prometheus metrics, and OpenTelemetry tracing across every API, database, and LLM triage call.",
    )
    add_table(
        doc,
        ["Day 18 Activity (Row 158–163)", "Effort", "Requirement & Pass Gate", "Repository Deliverable"],
        [
            ["Day 18 Kickoff & Objectives", "10 min", "Review CI/CD, Docker, OpenTelemetry goals; pass >= 3.5 lab / >= 80% quiz.", "README.md, AGENTS.md"],
            ["Video 1: CI/CD with GitHub Actions", "30 min", "Workflow runs lint, tests & build on PR; failing test blocks merge.", ".github/workflows/ci.yml"],
            ["Video 2: Containerized Docker Deploy", "95 min", "Multi-stage uv FastAPI Dockerfile + Compose (api + db + web) from clean clone.", "backend/Dockerfile, frontend/Dockerfile, docker-compose.yml"],
            ["Video 3: Logging & OpenTelemetry", "15 min", "Structured logs + trace across API & LLM showing latency and token count.", "backend/app/observability.py, llm_triage.py"],
            ["Lab: Ship the App", "125 min", "CI, Compose + /health, secrets via env, error/latency/cost dashboard, runbook.", "/health, /dashboard, /observability/summary, RUNBOOK.md"],
            ["Day 18 Knowledge Check", "25 min", "4 scenario Q&A: multi-stage builds, /health, trace vs log, missing env var.", "Section 7 (4/4 verified against key)"],
        ],
        [1.65, 0.65, 2.55, 1.95],
    )

    add_heading(doc, "Full-stack service layer summary", level=2)
    add_body(
        doc,
        "The Day 18 Ticket Service packages the core workflows built across Week 2–4 (ticket persistence, SLA "
        "calculation, PII-masked AI triage with manual fallback) into a clean three-container deployment:",
    )
    add_table(
        doc,
        ["Architecture Layer", "Technology Stack", "Primary Files", "Responsibility"],
        [
            ["Reverse Proxy & UI", "React 19, Vite 6, Nginx 1.27", "frontend/src/App.jsx, frontend/nginx.conf", "Serves SPA assets and proxies /api, /health, /dashboard to api:8000."],
            ["API & Lifecycle", "FastAPI, Uvicorn, Pydantic v2", "backend/app/main.py, schemas.py, config.py", "Startup config validation, request IDs, CRUD/triage API, /health & /metrics."],
            ["Persistence", "SQLAlchemy 2.0, Postgres 16 / SQLite", "backend/app/database.py, models.py", "Stores Ticket rows and TelemetryRecord metrics for daily cost queries."],
            ["AI Triage & Safety", "Regex PII masker, OTel Span, Fallback", "backend/app/llm_triage.py", "Masks emails/phones, emits LLM spans, falls back safely on errors."],
            ["Observability", "OpenTelemetry SDK, JSON Logger", "backend/app/observability.py, dashboard.py", "Collects spans, correlates JSON logs via trace_id, renders /dashboard."],
        ],
        [1.25, 1.45, 1.75, 2.35],
    )

    # -------------------------------------------------------------------------
    # Section 2: Video learning notes & practice activities
    # -------------------------------------------------------------------------
    add_heading(doc, "2. Video learning notes & practice activities", level=1)

    add_heading(doc, "Video 1 – CI/CD with GitHub Actions", level=2)
    add_body(
        doc,
        "GitHub Actions Tutorial for Beginners | 00:00–15:00 (15 min) | https://www.youtube.com/watch?v=0PbxpIao_EU",
        space_after=3,
    )
    add_body(
        doc,
        "Key takeaways: A GitHub Actions workflow automates software verification inside isolated cloud runners "
        "(ubuntu-latest) whenever an event trigger fires. Workflows declare one or more jobs that run in parallel "
        "or sequentially via needs dependencies, executing reusable marketplace actions (such as actions/checkout@v4 "
        "and astral-sh/setup-uv@v4) alongside shell steps. Treating CI as an automated quality gate ensures that "
        "formatting drift, lint bugs, broken tests, or container build regressions never reach the main branch.",
    )
    add_table(
        doc,
        ["CI Workflow Component", "Configuration in .github/workflows/ci.yml", "Merge-Blocking Enforcement"],
        [
            ["Triggers (on)", "pull_request (branches: [main]) and push (branches: [main])", "Runs automatically on every PR commit before human review."],
            ["Job 1: backend-ci", "uv sync --dev -> ruff check . -> ruff format --check . -> pytest --cov-fail-under=80", "Non-zero exit from Ruff or any failing test fails the PR check."],
            ["Job 2: frontend-ci", "setup-node@v4 (Node 22) -> npm install -> npm run build", "Blocks merge if JSX syntax or Vite bundling fails."],
            ["Job 3: docker-build", "needs: [backend-ci, frontend-ci] -> docker compose config -q -> build images -> curl /health", "Runs only after tests pass; verifies container boots healthy."],
        ],
        [1.35, 3.05, 2.4],
    )
    add_body(
        doc,
        "Practice activity: I added .github/workflows/ci.yml running Ruff lint/format checks, the Pytest suite with "
        "coverage enforcement, the Vite frontend build, Compose config validation, and container smoke testing. Under "
        "GitHub repository Settings -> Branches -> Branch protection rules, enabling 'Require status checks to pass "
        "before merging' for backend-ci, frontend-ci, and docker-build ensures any failing test blocks PR merge.",
    )
    add_figure(
        doc,
        "fig1_ci_gate.png",
        "Figure 1. Captured local CI gate verification: Ruff lint/format, CI/Compose YAML validation, and Vite production build.",
    )

    add_heading(doc, "Video 2 – Containerized Deployment with Docker", level=2)
    add_body(
        doc,
        "Corey Schafer | Python FastAPI Tutorial (Deploy with Docker: 13:04:21–14:23:36, 80 min) | "
        "https://www.youtube.com/watch?v=iukOehU5aF4",
        space_after=3,
    )
    add_body(
        doc,
        "Key takeaways: Shipping Python services cleanly requires isolating dependencies and build tooling from the "
        "final production image. Using a multi-stage Dockerfile with uv compiles bytecode and builds /opt/venv inside "
        "the builder stage, then copies only /opt/venv and app/ into a slim Debian runtime running as non-root appuser. "
        "On the frontend, a Node 22 builder compiles static assets into dist/ and hands them off to nginx:1.27-alpine. "
        "Coordinating db (PostgreSQL 16), api, and web in docker-compose.yml with service_healthy dependencies allows "
        "any teammate to run docker compose up --build -d from a clean clone without manual setup steps.",
    )
    add_table(
        doc,
        ["Compose Service", "Base / Multi-Stage Images", "Port & Volume", "Startup & Healthcheck Strategy"],
        [
            ["db", "postgres:16-alpine", "Internal 5432; volume pgdata", "pg_isready check every 5s (10 retries) before api starts."],
            ["api", "uv:python3.12-bookworm-slim -> python:3.12-slim-bookworm", "Host ${API_PORT:-8000}:8000", "depends_on db (service_healthy); probes GET /health every 10s."],
            ["web", "node:22-alpine -> nginx:1.27-alpine", "Host ${WEB_PORT:-3000}:80", "depends_on api (service_healthy); probes http://127.0.0.1:80/."],
        ],
        [0.95, 2.3, 1.45, 2.1],
    )
    add_body(
        doc,
        "Cloud deployment extension (Azure Container Apps): Pushing the verified fs-ticket-api and fs-ticket-web images "
        "to Azure Container Registry enables zero-downtime serverless container deployment. Secrets (SECRET_KEY, "
        "DATABASE_URL, LLM_API_KEY) are stored in Azure Key Vault and mounted as Container App secret references, "
        "HTTP readiness probes point to GET /health on port 8000, and a custom domain binds managed TLS certificates.",
    )

    add_heading(doc, "Video 3 – Logging, Monitoring and OpenTelemetry", level=2)
    add_body(
        doc,
        "OpenTelemetry Crash Course: Traces, Metrics & Logs | 00:00–10:00 (10 min) | "
        "https://www.youtube.com/watch?v=_VpBU0tynoM",
        space_after=3,
    )
    add_body(
        doc,
        "Key takeaways: OpenTelemetry standardizes telemetry collection across languages using one vendor-neutral SDK "
        "for traces, metrics, and logs. Rather than debugging blind with unstructured print() statements, emitting "
        "structured JSON logs enriched with the active OpenTelemetry trace_id and span_id lets engineers pivot from a "
        "failing log line straight to the exact trace span waterfall.",
    )
    add_table(
        doc,
        ["Telemetry Signal", "What It Answers", "Implementation in FS10 Ticket Service", "Recorded Fields"],
        [
            ["Traces (Spans)", "Where was time spent across API, DB, and LLM calls?", "TracerProvider + FastAPIInstrumentor + manual spans in main.py & llm_triage.py", "trace_id, span_id, parent_span_id, duration_ms, llm.latency_ms, llm.input_tokens, llm.output_tokens, llm.cost_usd"],
            ["Metrics", "Is error rate, p95 latency, or daily LLM spend rising?", "TelemetryRecord aggregation via /observability/summary and /metrics", "fs_http_requests_total, fs_http_errors_total, fs_http_latency_p95_ms, fs_llm_tokens_total, fs_llm_cost_usd_total"],
            ["Structured Logs", "What exact event happened for request_id X?", "log_structured() JSON lines written to stdout and ring buffer", "timestamp, level, service, event, request_id, trace_id, span_id, latency_ms, cost_usd, pii_masked"],
        ],
        [1.15, 1.55, 2.05, 2.05],
    )
    add_body(
        doc,
        "Activity – Span & Metric Sketch for the Ticket App: For every POST /api/tickets/triage request, the span "
        "hierarchy flows from root HTTP span [POST /api/tickets/triage] -> [tickets.create_and_triage] -> child LLM "
        "span [llm.triage_classification] (recording provider, model, latency_ms, input/output tokens, cost_usd, "
        "pii_masked, fallback_used) -> child DB span [db.save_ticket] (recording db.system, ticket.id, ticket.sla_hours). "
        "Operational alert thresholds are defined at error rate > 5%, p95 latency > 1500 ms, or /health returning HTTP 503.",
    )

    # -------------------------------------------------------------------------
    # Section 3: CI/CD Workflow, Dockerfiles & Compose Configuration
    # -------------------------------------------------------------------------
    add_heading(doc, "3. CI/CD pipeline & container definitions", level=1)
    add_body(
        doc,
        "Below are the production multi-stage backend Dockerfile and Docker Compose definitions built and validated "
        "for Day 18. Notice how backend/Dockerfile never copies tests/, .env, or build caches into the runtime stage, "
        "and docker-compose.yml passes runtime configuration strictly via environment variables with safe local defaults.",
    )
    add_code_block(
        doc,
        """# backend/Dockerfile — Multi-stage uv build + non-root runtime + HEALTHCHECK
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml ./
RUN uv venv /opt/venv && uv pip install --python /opt/venv/bin/python --no-cache .
COPY app ./app

FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN groupadd --system appgroup && useradd --system --gid appgroup --home-dir /app appuser
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /build/app ./app
RUN chown -R appuser:appgroup /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \\
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]""",
    )
    add_code_block(
        doc,
        """# Excerpt from docker-compose.yml — Reproducible db + api + web stack
services:
  db:
    image: postgres:16-alpine
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-ticketuser} -d ${POSTGRES_DB:-tickets_db}"]
      interval: 5s
      retries: 10
  api:
    build: { context: ./backend, dockerfile: Dockerfile }
    depends_on: { db: { condition: service_healthy } }
    environment:
      DATABASE_URL: postgresql+psycopg://${POSTGRES_USER:-ticketuser}:${POSTGRES_PASSWORD:-localdevpassword123}@db:5432/${POSTGRES_DB:-tickets_db}
      SECRET_KEY: ${SECRET_KEY:-local-dev-secret-key-override-in-prod-1234}
    ports: ["${API_PORT:-8000}:8000"]
  web:
    build: { context: ./frontend, dockerfile: Dockerfile }
    depends_on: { api: { condition: service_healthy } }
    ports: ["${WEB_PORT:-3000}:80"]""",
    )

    # -------------------------------------------------------------------------
    # Section 4: Config validation, secrets & health endpoint
    # -------------------------------------------------------------------------
    add_heading(doc, "4. Startup config validation, secret handling & /health check", level=1)
    add_body(
        doc,
        "A frequent production failure occurs when CI passes using mock or test environment variables, but the "
        "deployed container crashes mid-request because an environment variable or secret was omitted in staging or "
        "production. To eliminate silent misconfigurations, backend/app/config.py validates all required settings inside "
        "the FastAPI lifespan hook before accepting traffic. Missing SECRET_KEY, short secrets (<16 characters), "
        "placeholder secrets in production, or missing LLM_API_KEY when LLM_PROVIDER=openai immediately raise "
        "ConfigValidationError with a clear diagnostic message that never echoes secret values.",
    )
    add_table(
        doc,
        ["Environment Variable", "Required / Default", "Validation & Security Policy"],
        [
            ["DATABASE_URL", "Required (min_length=1)", "PostgreSQL URI in Compose/prod; SQLite path in unit tests. Never hardcode credentials."],
            ["SECRET_KEY", "Required (min_length=16)", "Fails fast if omitted; rejects 'replace-with' placeholder when APP_ENV=production."],
            ["LLM_PROVIDER / LLM_MODEL", "mock-safe / gpt-4o-mini", "Selects deterministic local classifier in CI or live OpenAI client in prod."],
            ["LLM_API_KEY", "Required if provider=openai", "Stored in .env (local) or GitHub/Key Vault secret store; never committed to Git."],
            ["OTEL_SERVICE_NAME", "fs-ticket-service", "Attaches OpenTelemetry Resource service.name across all spans and logs."],
        ],
        [1.65, 1.55, 3.6],
    )
    add_code_block(
        doc,
        """# backend/app/main.py — Dependency-aware health endpoint
@app.get("/health", response_model=HealthResponse, tags=["Operations"])
def health_check(response: Response) -> HealthResponse:
    \"\"\"Return service and database readiness; returns 503 if DB check fails.\"\"\"
    settings = get_settings()
    db_ok, db_detail = check_database_health()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        checks={"database": db_detail, "config": "ok"},
        timestamp=datetime.now(UTC),
    )""",
    )
    add_figure(
        doc,
        "fig2_health_config.png",
        "Figure 2. Startup fail-fast ConfigValidationError when SECRET_KEY is omitted, plus live GET /health and redacted /api/config/check.",
    )

    # -------------------------------------------------------------------------
    # Section 5: AI Triage, OpenTelemetry Traces, Logs & Dashboard
    # -------------------------------------------------------------------------
    add_heading(doc, "5. AI triage instrumentation, traces, structured logs & dashboard", level=1)
    add_body(
        doc,
        "Every ticket submitted to POST /api/tickets/triage runs through mask_pii() (redacting emails to "
        "[REDACTED_EMAIL] and phone numbers to [REDACTED_PHONE]) before LLM classification. Inside "
        "run_ai_triage(), an OpenTelemetry child span llm.triage_classification captures llm.latency_ms, "
        "llm.input_tokens, llm.output_tokens, llm.total_tokens, llm.cost_usd, and llm.pii_masked. If the LLM provider "
        "times out or errors, the span records the exception with StatusCode.ERROR, logs a WARNING event, and returns "
        "a safe manual_fallback ticket (HTTP 201) instead of dropping user requests.",
    )
    add_body(
        doc,
        "To verify end-to-end observability against a live server, five sequential triage requests (req-day18-01 "
        "through req-day18-05) were sent to Uvicorn on 127.0.0.1:8099, including PII-bearing tickets and one "
        "simulated LLM timeout fallback. Every signal correlated cleanly via request_id and trace_id:",
    )
    add_table(
        doc,
        ["Request ID", "Ticket Scenario", "Category / Priority / SLA", "PII Masked / Fallback", "LLM Latency / Tokens / Cost"],
        [
            ["req-day18-01", "Urgent SSO login outage (email included)", "access / critical / 4h", "pii_masked=True / ai", f"{first_triage['llm_latency_ms']} ms / 86 tok / ${first_triage['cost_usd']}"],
            ["req-day18-02", "Corporate VPN drops (phone included)", "network / high / 8h", "pii_masked=True / ai", "15.19 ms / 86 tok / $2.5e-05"],
            ["req-day18-03", "External monitor flickering on dock", "hardware / medium / 24h", "pii_masked=False / ai", "15.59 ms / 80 tok / $2.5e-05"],
            ["req-day18-04", "Invoice PDF export timeout error", "billing / high / 8h", "pii_masked=False / ai", "15.63 ms / 86 tok / $2.5e-05"],
            ["req-day18-05", "Simulated upstream LLM timeout", "general / medium / 24h", "fallback=True / manual_fallback", "0.16 ms / 0 tok / $0.0 (ERROR span)"],
        ],
        [0.95, 1.85, 1.4, 1.35, 1.25],
    )
    add_figure(
        doc,
        "fig3_otel_trace_logs.png",
        "Figure 3. End-to-end OpenTelemetry span hierarchy (API -> LLM triage -> DB save) and correlated JSON log lines for req-day18-01.",
    )
    add_body(
        doc,
        f"Aggregated observability totals recorded by GET /observability/summary and GET /metrics across this run: "
        f"{summary['total_requests']} tracked API requests, {summary['error_count']} error/fallback event "
        f"({summary['error_rate_pct']}% error rate), {summary['avg_latency_ms']} ms average latency, "
        f"{summary['p95_latency_ms']} ms P95 latency, {summary['total_llm_calls']} LLM calls totaling "
        f"{summary['total_tokens']} tokens, and ${summary['total_llm_cost_usd']:.5f} daily LLM cost.",
    )
    add_code_block(doc, f"# Captured live Prometheus output (GET /metrics)\n{prom_text}")
    add_figure(
        doc,
        "fig4_observability_dashboard.png",
        "Figure 4. Live /dashboard observability portal displaying errors, P95 latency, daily LLM cost, Prometheus /metrics, spans, and logs.",
    )

    # -------------------------------------------------------------------------
    # Section 6: Lab Ship the App, Operations Runbook & Test Suite
    # -------------------------------------------------------------------------
    add_heading(doc, "6. Practical lab: ship the app, runbook & test verification", level=1)
    add_table(
        doc,
        ["Lab Rubric Criterion", "Implemented Verification & Artifacts", "Status"],
        [
            ["1. CI Completeness", "ci.yml runs ruff check, ruff format --check, pytest (>=80% cov), vite build, compose config, docker build + /health smoke test.", "Complete"],
            ["2. Reproducible Deployment", "Multi-stage backend/Dockerfile & frontend/Dockerfile + docker-compose.yml (db + api + web) documented for clean clones.", "Complete"],
            ["3. Secret Handling", "All secrets outside Git (.gitignore + .env.example); startup fail-fast validation; redacted /api/config/check; PII masking in logs/LLM.", "Complete"],
            ["4. Observability", "OpenTelemetry spans (API/DB/LLM latency & tokens), correlated JSON logs, /metrics Prometheus endpoint, /observability/summary & /dashboard.", "Complete"],
            ["5. Operational Runbook", "RUNBOOK.md covers start/restart, log queries, /health diagnostics, secret rotation, LLM fallback handling, and rollback.", "Complete"],
        ],
        [1.55, 4.4, 0.85],
    )

    add_heading(doc, "Operational runbook quick reference (RUNBOOK.md)", level=2)
    add_bullet(doc, "cp .env.example .env && docker compose up --build -d  (starts db, api, web in health order)", bold_prefix="Start stack: ")
    add_bullet(doc, "docker compose restart api  |  docker compose down  (stops containers while preserving pgdata volume)", bold_prefix="Restart / Stop: ")
    add_bullet(doc, "docker compose logs -f api  or visit http://localhost:8000/dashboard and /observability/summary", bold_prefix="Logs & Cost Dashboard: ")
    add_bullet(doc, "curl -fsS http://localhost:8000/health  (200 healthy; 503 triggers DB connectivity inspection)", bold_prefix="Health Verification: ")
    add_bullet(doc, "Update SECRET_KEY / LLM_API_KEY in secret manager, then run docker compose up -d --force-recreate api", bold_prefix="Rotate Secrets: ")
    add_bullet(doc, "If ConfigValidationError appears, verify missing env vars in secret store; roll back by pinning previous image SHA.", bold_prefix="Incident & Rollback: ")

    add_heading(doc, "Automated test suite & coverage report", level=2)
    add_body(
        doc,
        "Running pytest -v --cov=app --cov-report=term-missing in backend/ executes 12 isolated unit and integration "
        "tests covering startup validation, health degradation, PII redaction, LLM fallback, OpenTelemetry span "
        "attributes, log correlation, and dashboard endpoints, achieving 96% total line coverage across 515 statements:",
    )
    add_table(
        doc,
        ["Module / Test File", "Stmts / Missed", "Coverage / Result", "Verified Scenarios"],
        [
            ["app/config.py, models.py, schemas.py, dashboard.py", "158 / 0", "100%", "Startup fail-fast rules, ORM schema, Pydantic validation, HTML dashboard render."],
            ["app/observability.py", "105 / 1", "99%", "Span collection, JSON log trace correlation, P95 latency, daily cost & Prometheus format."],
            ["app/main.py", "110 / 2", "98%", "Lifespan startup, middleware request_id/trace_id headers, /health 200 & 503, ticket routes."],
            ["app/database.py", "33 / 2", "94%", "SQLAlchemy engine pooling, session cleanup, SELECT 1 health probe."],
            ["app/llm_triage.py", "107 / 14", "87%", "Email/phone masking, deterministic triage, SLA hours, simulated LLM failure fallback."],
            ["Full Pytest Suite (3 files)", "515 / 19", "12 passed • 96%", "test_config_and_health.py (6), test_tickets_and_triage.py (4), test_observability.py (2)."],
        ],
        [2.05, 0.9, 1.15, 2.7],
    )
    add_figure(
        doc,
        "fig5_pytest_coverage.png",
        "Figure 5. Full pytest verification run (12 passed, 96% coverage across app/) and git status confirming .env/.venv exclusion.",
    )

    # -------------------------------------------------------------------------
    # Section 7: Day 18 Knowledge Check
    # -------------------------------------------------------------------------
    add_heading(doc, "7. Day 18 knowledge check", level=1)
    qa_items = [
        (
            "Q1. Why use multi-stage Docker builds?",
            "Multi-stage builds separate build-time dependencies (compilers, uv cache, Node toolchain) in the builder stage "
            "from the slim runtime stage. This yields significantly smaller images, faster container pulls, and a smaller "
            "attack surface because package managers and build tools are absent from production.",
        ),
        (
            "Q2. What should a health endpoint check?",
            "A health endpoint must verify both that the application process is responsive and that critical downstream "
            "dependencies (such as PostgreSQL connectivity via SELECT 1) are reachable, returning HTTP 200 when healthy "
            "and HTTP 503 (degraded) when a dependency check fails.",
        ),
        (
            "Q3. What is the difference between a trace and a log?",
            "A trace follows one complete request across service boundaries and nested operations (e.g., HTTP API -> LLM "
            "call -> DB save) with parent-child timing spans, whereas logs record discrete timestamped events. Correlating "
            "logs with trace_id lets engineers inspect both timeline performance and exact event payloads together.",
        ),
        (
            "Q4. CI passes, but the app fails on deploy due to a missing environment variable. How do you prevent this?",
            "Enforce fail-fast configuration validation at application startup (raising ConfigValidationError before "
            "serving requests), document all required variables in .env.example, and verify staging/production secret "
            "bindings as part of the deployment checklist.",
        ),
    ]
    for q_text, a_text in qa_items:
        add_callout_box(doc, q_text, a_text)

    # -------------------------------------------------------------------------
    # Section 8: My takeaway & Repository File Map
    # -------------------------------------------------------------------------
    add_heading(doc, "8. My takeaway & repository artifact map", level=1)
    add_body(
        doc,
        "Day 18 demonstrated that production readiness is built into the engineering workflow rather than bolted on at "
        "release time. Automated GitHub Actions gates enforce Ruff formatting and Pytest coverage before any code "
        "merges; multi-stage Dockerfiles and Compose guarantee identical behavior across laptops and cloud containers; "
        "startup validation prevents missing environment secrets from causing silent runtime failures; and "
        "OpenTelemetry spans paired with structured JSON logs and daily cost queries make both reliability and LLM "
        "spend continuously measurable.",
    )
    add_table(
        doc,
        ["File Path", "Purpose in Day 18 Deliverable"],
        [
            [".github/workflows/ci.yml", "PR/push CI workflow: Ruff lint/format, pytest >=80% coverage, Vite build, Compose & Docker build."],
            ["backend/Dockerfile & frontend/Dockerfile", "Multi-stage uv FastAPI non-root image and Node 22 -> Nginx Alpine image."],
            ["docker-compose.yml & .env.example", "Reproducible PostgreSQL 16 + API + Web stack and documented environment template."],
            ["backend/app/config.py, database.py, main.py", "Startup fail-fast config validation, SQLAlchemy 2.0 session & /health + /metrics + /dashboard routes."],
            ["backend/app/llm_triage.py & observability.py", "PII masking, manual fallback, OpenTelemetry span tracing, and structured JSON logging."],
            ["RUNBOOK.md & README.md", "Operational runbook (restart, logs, health, secret rotation, rollback) and setup guide."],
            ["scripts/capture_all_evidence.py & generate_day18_doc.py", "Reproducible verification, screenshot capture, and bordered DOCX generator."],
        ],
        [2.55, 4.25],
    )

    try:
        doc.save(OUT_DOCX)
        saved_path = OUT_DOCX
    except PermissionError:
        saved_path = ROOT / "Day_18_FS10_CICD_Deployment_Observability_Expanded.docx"
        doc.save(saved_path)
    print(f"Generated expanded bordered DOCX: {saved_path} ({saved_path.stat().st_size} bytes)")


if __name__ == "__main__":
    build_document()
