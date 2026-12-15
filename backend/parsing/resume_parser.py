"""Stateless, layout-aware resume text extraction (.pdf, .docx, .txt) and entity parsing."""

import io
import logging
import os
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

from backend.core.constants import VALID_SENIORITY_LEVELS, VALID_WORKPLACE_TYPES

logger = logging.getLogger("job_tracker.resume")

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB
SUPPORTED_RESUME_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")

# Canonical skills taxonomy: (regex_pattern, canonical_label)
_SKILL_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bpython\b", "Python"),
    (r"\bfastapi\b", "FastAPI"),
    (r"\bdjango\b", "Django"),
    (r"\bflask\b", "Flask"),
    (r"\bsqlalchemy\b", "SQLAlchemy"),
    (r"\bpydantic\b", "Pydantic"),
    (r"\bcelery\b", "Celery"),
    (r"\bjavascript\b", "JavaScript"),
    (r"\btypescript\b", "TypeScript"),
    (r"\breact(?:\.js|js)?\b", "React"),
    (r"\bnext\.?js\b", "Next.js"),
    (r"\bnode\.?js\b", "Node.js"),
    (r"\bexpress(?:\.js)?\b", "Express"),
    (r"\bvue(?:\.js)?\b", "Vue.js"),
    (r"\bangular\b", "Angular"),
    (r"\btailwind(?:\s*css)?\b", "Tailwind CSS"),
    (r"\bhtml5?\b", "HTML"),
    (r"\bcss3?\b", "CSS"),
    (r"\bjava\b", "Java"),
    (r"\bspring\s*boot\b", "Spring Boot"),
    (r"\bkotlin\b", "Kotlin"),
    (r"\bgolang\b|\bgo\b", "Go"),
    (r"\brust\b", "Rust"),
    (r"c\+\+", "C++"),
    (r"c#", "C#"),
    (r"\.net\b", ".NET"),
    (r"\bsql\b", "SQL"),
    (r"\bpostgres(?:ql)?\b", "PostgreSQL"),
    (r"\bmysql\b", "MySQL"),
    (r"\bsqlite\b", "SQLite"),
    (r"\bmongodb\b", "MongoDB"),
    (r"\bredis\b", "Redis"),
    (r"\belasticsearch\b", "Elasticsearch"),
    (r"\bkafka\b", "Kafka"),
    (r"\brabbitmq\b", "RabbitMQ"),
    (r"\bgraphql\b", "GraphQL"),
    (r"\brest(?:ful)?\s*apis?\b|\brest\b", "REST API"),
    (r"\bgrpc\b", "gRPC"),
    (r"\bdocker\b", "Docker"),
    (r"\bkubernetes\b|\bk8s\b", "Kubernetes"),
    (r"\bterraform\b", "Terraform"),
    (r"\baws\b|amazon web services", "AWS"),
    (r"\bgcp\b|google cloud", "GCP"),
    (r"\bazure\b", "Azure"),
    (r"\blinux\b", "Linux"),
    (r"\bgit\b", "Git"),
    (r"\bci/?cd\b|github actions", "CI/CD"),
    (r"\bpandas\b", "Pandas"),
    (r"\bnumpy\b", "NumPy"),
    (r"\bpytorch\b", "PyTorch"),
    (r"\btensorflow\b", "TensorFlow"),
    (r"\bscikit-?learn\b", "Scikit-learn"),
    (r"\bspark\b|pyspark", "Apache Spark"),
    (r"\bairflow\b", "Apache Airflow"),
    (r"\bplaywright\b", "Playwright"),
    (r"\bpytest\b", "Pytest"),
)

_ROLE_PATTERN = re.compile(
    r"\b("
    r"(?:(?:senior|sr\.?|junior|jr\.?|lead|staff|principal|associate|mid[- ]level)\s+)?"
    r"(?:software|backend|back-end|frontend|front-end|full[- ]?stack|python|java|node\.?js|react|"
    r"data|ml|machine learning|ai|devops|cloud|platform|site reliability|sre|security|"
    r"mobile|ios|android|qa|automation|api|systems|embedded|solutions|product)"
    r"\s+"
    r"(?:engineer|developer|architect|scientist|analyst|manager|lead|consultant)"
    r"|(?:tech(?:nical)?\s+lead|engineering\s+manager|product\s+manager|data\s+engineer|devops\s+engineer)"
    r")\b",
    re.IGNORECASE,
)

_LOCATION_COUNTRY_MAP: tuple[tuple[str, str, str], ...] = (
    (r"\bbengaluru\b|\bbangalore\b", "Bengaluru", "IN"),
    (r"\bhyderabad\b", "Hyderabad", "IN"),
    (r"\bpune\b", "Pune", "IN"),
    (r"\bmumbai\b", "Mumbai", "IN"),
    (r"\bchennai\b", "Chennai", "IN"),
    (r"\bnoida\b", "Noida", "IN"),
    (r"\bgurgaon\b|\bgurugram\b", "Gurugram", "IN"),
    (r"\bnew delhi\b|\bdelhi\b", "Delhi", "IN"),
    (r"\bindia\b", "India", "IN"),
    (r"\bsan francisco\b", "San Francisco", "US"),
    (r"\bnew york\b|\bnyc\b", "New York", "US"),
    (r"\bseattle\b", "Seattle", "US"),
    (r"\baustin\b", "Austin", "US"),
    (r"\bboston\b", "Boston", "US"),
    (r"\bunited states\b|\bu\.s\.a\.?\b|\busa\b", "United States", "US"),
    (r"\blondon\b", "London", "GB"),
    (r"\bunited kingdom\b|\bu\.k\.?\b", "United Kingdom", "GB"),
    (r"\btoronto\b", "Toronto", "CA"),
    (r"\bvancouver\b", "Vancouver", "CA"),
    (r"\bcanada\b", "Canada", "CA"),
    (r"\bberlin\b", "Berlin", "DE"),
    (r"\bmunich\b", "Munich", "DE"),
    (r"\bgermany\b", "Germany", "DE"),
    (r"\bsingapore\b", "Singapore", "SG"),
    (r"\bsydney\b", "Sydney", "AU"),
    (r"\bmelbourne\b", "Melbourne", "AU"),
    (r"\baustralia\b", "Australia", "AU"),
    (r"\bdubai\b", "Dubai", "AE"),
    (r"\bamsterdam\b", "Amsterdam", "NL"),
)

_YEARS_EXP_RE = re.compile(
    r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|software\s+|industry\s+|relevant\s+)?experience\b",
    re.IGNORECASE,
)
_DATE_RANGE_RE = re.compile(
    r"\b((?:19|20)\d{2})\s*[-–—to]+\s*((?:19|20)\d{2}|present|current|now)\b",
    re.IGNORECASE,
)

_SECTION_HEADERS = {
    "summary": ("summary", "professional summary", "profile", "about", "about me", "objective"),
    "skills": ("skills", "technical skills", "core competencies", "tech stack", "technologies"),
    "experience": ("experience", "work experience", "employment", "professional experience", "career history"),
    "education": ("education", "academic background", "qualifications"),
    "projects": ("projects", "key projects", "selected projects"),
}


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = re.sub(r"\s+", " ", str(item)).strip(" ,;|•·-")
        if not clean:
            continue
        low = clean.lower()
        if low not in seen:
            seen.add(low)
            out.append(clean)
    return out


def _words_to_lines(words: list[dict[str, Any]]) -> str:
    if not words:
        return ""
    sorted_words = sorted(words, key=lambda w: (round(float(w["top"]) / 3.0), float(w["x0"])))
    lines: list[list[dict[str, Any]]] = []
    for w in sorted_words:
        if not lines:
            lines.append([w])
            continue
        prev_top = float(lines[-1][0]["top"])
        if abs(float(w["top"]) - prev_top) <= 4.0:
            lines[-1].append(w)
        else:
            lines.append([w])
    rendered: list[str] = []
    for line_words in lines:
        line_words.sort(key=lambda w: float(w["x0"]))
        line_str = " ".join(str(w.get("text", "")) for w in line_words if w.get("text")).strip()
        if line_str:
            rendered.append(line_str)
    return "\n".join(rendered).strip()


def _extract_pdf_page_text(page: Any) -> str:
    """Extracts text from a pdfplumber page using single-pass word geometry (no slow page.crop)."""
    words = page.extract_words(keep_blank_chars=False) or []
    width = float(getattr(page, "width", 0) or 0)

    if len(words) >= 20 and width > 0:
        mid_min = width * 0.32
        mid_max = width * 0.65
        best_gutter: float | None = None
        best_cross = len(words)
        for frac in range(34, 64, 4):
            split_x = width * (frac / 100.0)
            crossing = sum(1 for w in words if float(w["x0"]) < split_x < float(w["x1"]))
            left_cnt = sum(1 for w in words if float(w["x1"]) <= split_x)
            right_cnt = sum(1 for w in words if float(w["x0"]) >= split_x)
            if left_cnt >= 8 and right_cnt >= 12 and crossing < best_cross:
                best_cross = crossing
                best_gutter = split_x

        if best_gutter is not None and best_cross <= max(2, int(len(words) * 0.03)):
            if mid_min <= best_gutter <= mid_max:
                left_words = [w for w in words if float(w["x1"]) <= best_gutter]
                right_words = [w for w in words if float(w["x0"]) >= best_gutter]
                left_txt = _words_to_lines(left_words)
                right_txt = _words_to_lines(right_words)
                if left_txt and right_txt:
                    return f"{left_txt}\n\n{right_txt}"

    if words:
        return _words_to_lines(words)
    return (page.extract_text() or "").strip()


def _extract_pdf_text(content: bytes) -> str:
    import pdfplumber  # local import keeps startup fast when unused

    t0 = time.monotonic()
    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        total_pages = min(len(pdf.pages), 20)
        for page in pdf.pages[:20]:
            txt = _extract_pdf_page_text(page)
            if txt:
                pages_text.append(txt)
    logger.info(
        "[resume] PDF text extracted (%d page(s)) in %.2fs",
        total_pages,
        time.monotonic() - t0,
    )
    return "\n\n".join(pages_text).strip()


def _extract_docx_text(content: bytes) -> str:
    ns_w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            xml_names = [
                name
                for name in zf.namelist()
                if name == "word/document.xml"
                or (name.startswith("word/header") and name.endswith(".xml"))
            ]
            if "word/document.xml" not in xml_names:
                raise ValueError("Invalid DOCX archive: missing word/document.xml.")

            # Read headers first, then main document body
            ordered = sorted([n for n in xml_names if n != "word/document.xml"]) + [
                "word/document.xml"
            ]
            for name in ordered:
                raw_xml = zf.read(name)
                root = ET.fromstring(raw_xml)
                for p in root.iter(f"{ns_w}p"):
                    runs = [t.text for t in p.iter(f"{ns_w}t") if t.text]
                    line = "".join(runs).strip()
                    if line:
                        paragraphs.append(line)
    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid or corrupted DOCX file.") from exc
    return "\n".join(paragraphs).strip()


def extract_text_from_resume(filename: str, content: bytes) -> str:
    """Extracts clean text from .pdf, .docx, or .txt/.md resume files."""
    if not content:
        raise ValueError("Uploaded resume file is empty.")
    if len(content) > MAX_RESUME_BYTES:
        raise ValueError("Resume file is too large (maximum 5 MB).")

    ext = os.path.splitext((filename or "").strip().lower())[1]
    if ext not in SUPPORTED_RESUME_EXTENSIONS:
        raise ValueError("Unsupported file format. Please upload a .pdf, .docx, or .txt resume.")

    if ext == ".pdf":
        text = _extract_pdf_text(content)
    elif ext == ".docx":
        text = _extract_docx_text(content)
    else:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="replace")

    cleaned = re.sub(r"\r\n?", "\n", text or "").strip()
    if len(cleaned) < 20:
        raise ValueError(
            "Could not extract readable text from this file. "
            "If this is a scanned image PDF, export a text-based PDF or .docx/.txt resume."
        )
    return cleaned


def _split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        low = line.lower().strip(":-• ")
        matched_section = None
        if len(low) <= 40:
            for sec_name, aliases in _SECTION_HEADERS.items():
                if low in aliases:
                    matched_section = sec_name
                    break
        if matched_section:
            current = matched_section
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v) for k, v in sections.items()}


def _normalize_title(raw: str) -> str:
    words = raw.strip().split()
    normalized: list[str] = []
    upper_tokens = {"ai", "ml", "qa", "sre", "ui", "ux", "api", "ios"}
    for w in words:
        clean_w = w.strip(".")
        if clean_w.lower() in upper_tokens:
            normalized.append(clean_w.upper())
        elif clean_w.lower() == "node.js":
            normalized.append("Node.js")
        elif clean_w.lower() == "sr":
            normalized.append("Senior")
        elif clean_w.lower() == "jr":
            normalized.append("Junior")
        else:
            normalized.append(clean_w.capitalize())
    return " ".join(normalized)


def _infer_years_experience(text: str, exp_section: str) -> int | None:
    explicit_matches = [int(m.group(1)) for m in _YEARS_EXP_RE.finditer(text)]
    if explicit_matches:
        return max(0, min(max(explicit_matches), 45))

    source = exp_section or text
    current_year = datetime.now(timezone.utc).year
    spans: list[tuple[int, int]] = []
    for m in _DATE_RANGE_RE.finditer(source):
        start_y = int(m.group(1))
        end_raw = m.group(2).lower()
        end_y = current_year if end_raw in ("present", "current", "now") else int(end_raw)
        if 1980 <= start_y <= current_year and start_y <= end_y <= current_year + 1:
            spans.append((start_y, end_y))
    if not spans:
        return None
    earliest = min(s[0] for s in spans)
    latest = max(s[1] for s in spans)
    return max(0, min(latest - earliest, 45))


def _infer_seniority(titles: list[str], years: int | None, text: str) -> list[str]:
    levels: list[str] = []
    joined_titles = " ".join(titles).lower()
    if "intern" in joined_titles:
        levels.append("intern")
    if "junior" in joined_titles or "associate" in joined_titles:
        levels.append("junior")
    if "senior" in joined_titles:
        levels.append("senior")
    if "staff" in joined_titles:
        levels.append("staff")
    if "lead" in joined_titles or "principal" in joined_titles:
        levels.append("lead")
    if "manager" in joined_titles:
        levels.append("manager")

    if not levels and years is not None:
        if years <= 1:
            levels.append("junior")
        elif years <= 4:
            levels.append("mid_level")
        elif years <= 8:
            levels.append("senior")
        else:
            levels.extend(["senior", "staff"])
    elif not levels and re.search(r"\bmid[- ]level\b", text, re.IGNORECASE):
        levels.append("mid_level")

    return [lvl for lvl in _dedupe_preserve_order(levels) if lvl in VALID_SENIORITY_LEVELS]


def extract_profile_from_resume_text(text: str) -> dict[str, Any]:
    """Deterministically extracts structured JobHQ candidate criteria from resume text."""
    sections = _split_sections(text)
    header_and_summary = "\n".join(
        [sections.get("header", ""), sections.get("summary", ""), sections.get("experience", "")[:1200]]
    )

    # 1. Skills
    skills: list[str] = []
    for pattern, label in _SKILL_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            skills.append(label)
    skills = _dedupe_preserve_order(skills)

    # 2. Target titles (prioritize header, summary, experience)
    raw_titles: list[str] = []
    for match in _ROLE_PATTERN.finditer(header_and_summary):
        raw_titles.append(_normalize_title(match.group(1)))
    target_titles = _dedupe_preserve_order(raw_titles)[:6]

    # 3. Experience & seniority
    years_experience = _infer_years_experience(text, sections.get("experience", ""))
    seniority_levels = _infer_seniority(target_titles, years_experience, text)

    # 4. Workplace preferences
    workplace_types: list[str] = []
    top_text = "\n".join([sections.get("header", ""), sections.get("summary", "")])
    if re.search(r"\bremote\b", top_text, re.IGNORECASE):
        workplace_types.append("remote")
    if re.search(r"\bhybrid\b", top_text, re.IGNORECASE):
        workplace_types.append("hybrid")
    if re.search(r"\bon[- ]?site\b|\bin[- ]office\b", top_text, re.IGNORECASE):
        workplace_types.append("on_site")
    workplace_types = [wt for wt in _dedupe_preserve_order(workplace_types) if wt in VALID_WORKPLACE_TYPES]

    # 5. Preferred locations & countries (check header/summary first, then full text)
    locations: list[str] = []
    countries: list[str] = []
    geo_scope = top_text if top_text.strip() else text[:1200]
    for pattern, city_or_country, iso_code in _LOCATION_COUNTRY_MAP:
        if re.search(pattern, geo_scope, re.IGNORECASE):
            locations.append(city_or_country)
            countries.append(iso_code)
    preferred_locations = _dedupe_preserve_order(locations)[:5]
    preferred_countries = _dedupe_preserve_order(countries)[:4]

    # 6. Summary
    summary_source = sections.get("summary", "").strip()
    if not summary_source:
        header_lines = [
            ln
            for ln in sections.get("header", "").splitlines()
            if "@" not in ln and "http" not in ln.lower() and len(ln) > 35
        ]
        summary_source = " ".join(header_lines[:3]).strip()
    resume_summary = re.sub(r"\s+", " ", summary_source)[:360].strip()

    return {
        "target_titles": target_titles,
        "skills": skills,
        "keywords": skills[:8],
        "seniority_levels": seniority_levels,
        "workplace_types": workplace_types,
        "preferred_countries": preferred_countries,
        "preferred_locations": preferred_locations,
        "years_experience": years_experience,
        "resume_summary": resume_summary,
    }
