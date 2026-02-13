from __future__ import annotations

import argparse
import csv
import io
import json
import re
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    abort,
    after_this_request,
    jsonify,
    render_template,
    request,
    send_file,
    send_from_directory,
)
from werkzeug.utils import secure_filename

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    REPORTLAB_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    A4 = None
    ImageReader = None
    pdfmetrics = None
    TTFont = None
    canvas = None
    REPORTLAB_IMPORT_ERROR = exc

try:
    from PIL import Image, ImageOps

    PIL_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Image = None
    ImageOps = None
    PIL_IMPORT_ERROR = exc

PROBLEM_SECTIONS = [
    {
        "section": "Identification / Documentation",
        "issues": [
            ("missing_tag_plate", "Missing tag plate", "Отсутствует бирка (тэг)"),
            (
                "wrong_tag_plate",
                "Wrong tag plate (mismatched tag)",
                "Неправильная бирка (не совпадает тэг)",
            ),
            (
                "illegible_tag",
                "Illegible tag / damaged nameplate",
                "Бирка не читается / табличка повреждена",
            ),
            (
                "missing_panel_label",
                "Missing instrument label in panel/marshalling",
                "Нет маркировки прибора в шкафу/маршаллинге",
            ),
            (
                "asbuilt_pid_mismatch",
                "As-built / P&ID mismatch",
                "Несоответствие 'как смонтировано' и [P&ID] (схема трубопроводов и КИП)",
            ),
            (
                "missing_calibration_label",
                "Missing calibration label / expired calibration sticker",
                "Нет стикера калибровки / калибровка просрочена",
            ),
        ],
    },
    {
        "section": "Cable / Wiring / Termination",
        "issues": [
            ("damaged_cable", "Cable insulation damaged", "Повреждена изоляция жил"),
            (
                "cable_jacket_aged",
                "Cable jacket cracked / aged",
                "Трещины/старение внешней оболочки кабеля",
            ),
            ("exposed_conductors", "Exposed conductors", "Оголенные жилы"),
            ("loose_terminal", "Loose terminals", "Ослаблены клеммы"),
            (
                "wrong_termination",
                "Wrong termination / wrong core landed",
                "Неправильное подключение / жила не туда посажена",
            ),
            (
                "missing_ferrules",
                "Missing ferrules / poor crimp",
                "Нет наконечников (гильз) / плохая обжимка",
            ),
            ("terminal_corrosion", "Corrosion on terminals", "Коррозия на клеммах"),
            (
                "shield_grounding_issue",
                "Shield not connected / incorrect shield grounding",
                "Экран не подключен / неправильное заземление экрана",
            ),
            (
                "cable_not_secured",
                "Cable not secured (no clamp/tie)",
                "Кабель не закреплен (нет хомутов/крепежа)",
            ),
            (
                "wrong_cable_type",
                "Wrong cable type (unshielded, wrong pair, etc.)",
                "Неправильный тип кабеля (без экрана, не та пара и т.п.)",
            ),
            (
                "high_resistance_or_open",
                "High resistance / open circuit suspected",
                "Подозрение на большое сопротивление / обрыв цепи",
            ),
            (
                "short_circuit_suspected",
                "Short circuit suspected",
                "Подозрение на короткое замыкание",
            ),
        ],
    },
    {
        "section": "Glands / Entries / Junction Boxes",
        "issues": [
            (
                "broken_gland",
                "Damaged cable gland",
                "Сломана кабельная [gland] (гермоввод)",
            ),
            (
                "wrong_gland_size",
                "Incorrect gland size",
                "Неправильный размер гермоввода",
            ),
            (
                "missing_gland_seal",
                "Missing gland seal / insert",
                "Нет уплотнения/вставки гермоввода",
            ),
            ("missing_blanking_plug", "Missing blanking plug", "Нет заглушки"),
            (
                "open_unused_entry",
                "Open/unused entry (IP rating compromised)",
                "Открытый/неиспользуемый ввод (нарушен [IP] (степень защиты корпуса))",
            ),
            (
                "loose_gland",
                "Loose gland / loose locknut",
                "Гермо-ввод/контргайка ослаблены",
            ),
            (
                "water_ingress_jb",
                "Water ingress signs in JB",
                "Следы попадания воды в [JB] (соединительная коробка)",
            ),
            (
                "condensation_enclosure",
                "Condensation inside enclosure",
                "Конденсат внутри корпуса",
            ),
            ("corrosion_jb", "Corrosion inside JB", "Коррозия внутри коробки"),
            (
                "enclosure_gasket_damaged",
                "Enclosure gasket damaged",
                "Повреждена прокладка крышки",
            ),
            (
                "cover_not_closed",
                "Cover not properly closed / missing screws",
                "Крышка закрыта неплотно / нет винтов",
            ),
            (
                "wrong_enclosure_rating",
                "Wrong enclosure rating (non-Ex / wrong IP)",
                "Неподходящий корпус (не [Ex] (взрывозащита) / не тот IP)",
            ),
        ],
    },
    {
        "section": "Mechanical / Mounting",
        "issues": [
            (
                "loose_mounting",
                "Loose mounting / bracket damaged",
                "Ослаблено крепление / кронштейн поврежден",
            ),
            (
                "vibration_issue",
                "Vibration issue (instrument not supported)",
                "Проблема вибрации (нет нормальной опоры/фиксации)",
            ),
            (
                "impulse_tubing_damaged",
                "Bent/damaged impulse tubing",
                "Импульсная трубка погнута/повреждена",
            ),
            (
                "missing_tubing_supports",
                "Missing supports for tubing/cable",
                "Нет опор/креплений трубки или кабеля",
            ),
            (
                "conduit_tray_damage",
                "Damaged conduit / tray issue near instrument",
                "Поврежден металлорукав/гофра или проблемы с лотком рядом",
            ),
            (
                "missing_protective_cover",
                "Protective cover missing (sun/rain shield)",
                "Нет защитного козырька (от солнца/дождя)",
            ),
        ],
    },
    {
        "section": "Process / Tubing / Valves",
        "issues": [
            (
                "impulse_leak",
                "Impulse line leakage suspected",
                "Подозрение на утечку по импульсной линии",
            ),
            (
                "impulse_line_blocked",
                "Impulse line blocked / plugged suspected",
                "Подозрение на засор импульсной линии",
            ),
            (
                "incorrect_manifold_position",
                "Incorrect manifold position",
                "Неправильное положение манифольда",
            ),
            ("manifold_leakage", "Manifold leakage", "Утечка на манифольде"),
            (
                "missing_vent_drain_plug",
                "Missing vent/drain plug",
                "Нет пробки вентиля/дренажа",
            ),
            (
                "capillary_damage",
                "Capillary damage (remote seal)",
                "Повреждена капиллярная линия (remote seal)",
            ),
            (
                "freezing_heat_trace_issue",
                "Evidence of freezing / heat trace issue",
                "Признаки замерзания / проблема с обогревом (heat trace)",
            ),
        ],
    },
    {
        "section": "Instrument Condition / Performance",
        "issues": [
            (
                "physical_damage",
                "Physical damage to transmitter/body",
                "Механическое повреждение прибора/корпуса",
            ),
            (
                "display_fault",
                "Display not working / unreadable",
                "Дисплей не работает / не читается",
            ),
            ("no_power_signal", "No power / no signal", "Нет питания / нет сигнала"),
            (
                "unstable_reading",
                "Unstable reading / noise",
                "Показания скачут / шум",
            ),
            (
                "out_of_range_signal",
                "Out of range / saturated signal",
                "Выход за диапазон / сигнал 'в упоре'",
            ),
            (
                "drift_recalibration_required",
                "Drift suspected / recalibration required",
                "Подозрение на дрейф / нужна перекалибровка",
            ),
            (
                "wrong_range_config",
                "Wrong range / wrong configuration",
                "Неправильный диапазон / неправильная настройка",
            ),
            (
                "wrong_units_scaling",
                "Wrong units / wrong scaling",
                "Неправильные единицы / неправильное масштабирование",
            ),
            (
                "dcs_plc_mapping_issue",
                "Incorrect DCS/PLC mapping suspected",
                "Подозрение на неправильную привязку в [DCS/PLC] (система управления/контроллер)",
            ),
        ],
    },
    {
        "section": "Earthing / Bonding / EMC",
        "issues": [
            (
                "missing_protective_earth",
                "Missing protective earth connection",
                "Нет защитного заземления",
            ),
            (
                "poor_bonding",
                "Poor bonding / loose earth lug",
                "Плохое уравнивание потенциалов / ослаблена клемма земли",
            ),
            ("ground_loop_suspected", "Ground loop suspected", "Подозрение на петлю земли"),
            (
                "emc_issue_suspected",
                "EMC issue suspected (routing near VFD/power)",
                (
                    "Подозрение на [EMC] (электромагнитная совместимость), "
                    "трасса рядом с [VFD] (частотник) / силовыми"
                ),
            ),
        ],
    },
    {
        "section": "Safety / Compliance",
        "issues": [
            (
                "missing_ex_label",
                "Ex certification label missing / unclear",
                "Нет/нечитаема табличка [Ex] (взрывозащита)",
            ),
            (
                "wrong_ex_gland",
                "Incorrect cable gland for Ex area",
                "Неправильный гермоввод для Ex-зоны",
            ),
            (
                "unauthorized_modification",
                "Unauthorized modification / noncompliant installation",
                "Несанкционированные переделки / монтаж не по требованиям",
            ),
        ],
    },
]


HEADER_HINTS = {
    "tag",
    "tag no",
    "tag number",
    "tag_no",
    "tagno",
    "tic",
    "equipment tag",
    "instrument tag",
    "instrument",
    "equipment",
}

DEFAULT_LOCATION_TAG = "GB090-271-0581"
PDF_FONT_NAME = "LizaReportFont"
PDF_IMAGE_MAX_SIDE_PX = 2200
PDF_IMAGE_JPEG_QUALITY = 88
EQUIPMENT_OPTIONS = [
    "U-27102-K01",
    "U-27102-K02",
    "U-27102-K03",
    "U-27102-HE01",
    "U-27102-HE02",
    "U-27102-HE03",
    "U-27102-V06",
    "U-27102-V07",
    "U-27102-V08",
]
DEFAULT_STRUCTURE_CANDIDATES = [
    Path("123/1.txt"),
    Path("123/1_2.txt"),
    Path("123/123.txt"),
]
STRUCTURE_LINE_RE = re.compile(r"([A-Z0-9]+(?:-[A-Z0-9]+)+)\s{2,}(.+)$")
MAJOR_EQUIPMENT_RE = re.compile(r"^U-27102-(?:K\d{2}|HE\d{2}|V\d{2})$")


def _build_problem_catalog() -> list[dict[str, str]]:
    catalog: list[dict[str, str]] = []
    for section in PROBLEM_SECTIONS:
        name = section["section"]
        for issue_id, en, ru in section["issues"]:
            catalog.append({"section": name, "id": issue_id, "en": en, "ru": ru})
    return catalog


PROBLEM_CATALOG = _build_problem_catalog()


def _dedupe_keep_order(values: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw).strip()
        key = value.lower()
        if not value or key in seen:
            continue
        seen.add(key)
        out.append(value)
    return out


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _save_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_header_name(value: str) -> str:
    normalized = "".join(ch if ch.isalnum() else " " for ch in value.lower())
    return " ".join(normalized.split())


def _parse_tags(raw_text: str) -> list[str]:
    text = raw_text.strip()
    if not text:
        return []

    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel

    rows = [
        [cell.strip() for cell in row]
        for row in csv.reader(io.StringIO(text), dialect)
        if any(cell.strip() for cell in row)
    ]
    if not rows:
        return []

    header = [_normalize_header_name(cell) for cell in rows[0]]
    tag_idx = 0
    for idx, name in enumerate(header):
        if name in HEADER_HINTS:
            tag_idx = idx
            break

    has_header = bool(header) and header[tag_idx] in HEADER_HINTS
    data_rows = rows[1:] if has_header and len(rows) > 1 else rows
    values = [row[tag_idx] for row in data_rows if tag_idx < len(row)]
    return _dedupe_keep_order(values)


def _detect_structure_file() -> Path | None:
    for candidate in DEFAULT_STRUCTURE_CANDIDATES:
        resolved = candidate.resolve()
        if resolved.exists():
            return resolved
    return None


def _read_text_with_fallback(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "utf-16-le", "cp1251", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _equipment_sort_key(code: str) -> tuple[int, int, str]:
    match = re.match(r"^U-27102-(K|HE|V)(\d+)$", code)
    if not match:
        return (99, 9999, code)
    group_order = {"K": 1, "HE": 2, "V": 3}
    return (group_order.get(match.group(1), 99), int(match.group(2)), code)


def _extract_structure_nodes(text: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line:
            continue
        match = STRUCTURE_LINE_RE.search(line)
        if not match:
            continue

        code = match.group(1).strip()
        description = match.group(2).strip()
        if not code or not description or code in seen:
            continue

        level = line[: match.start(1)].count("|")
        nodes.append({"code": code, "description": description, "level": level})
        seen.add(code)
    return nodes


def _load_structure_nodes(structure_file: Path | None) -> list[dict[str, Any]]:
    if structure_file is None or not structure_file.exists():
        return []
    try:
        text = _read_text_with_fallback(structure_file)
    except OSError:
        return []
    return _extract_structure_nodes(text)


def _equipment_from_structure(nodes: list[dict[str, Any]]) -> list[str]:
    equipment = [
        str(node.get("code", "")).strip()
        for node in nodes
        if MAJOR_EQUIPMENT_RE.match(str(node.get("code", "")).strip())
    ]
    return sorted(_dedupe_keep_order(equipment), key=_equipment_sort_key)


def _build_equipment_link_map(
    nodes: list[dict[str, Any]],
    equipment_codes: list[str],
) -> dict[str, list[dict[str, str]]]:
    first_idx: dict[str, int] = {}
    for idx, node in enumerate(nodes):
        code = str(node.get("code", "")).strip()
        if code and code not in first_idx:
            first_idx[code] = idx

    link_map: dict[str, list[dict[str, str]]] = {}
    for equipment_code in equipment_codes:
        root_idx = first_idx.get(equipment_code)
        if root_idx is None:
            link_map[equipment_code] = []
            continue

        root_level = int(nodes[root_idx].get("level", 0))
        subtree = [nodes[root_idx]]
        for node in nodes[root_idx + 1 :]:
            level = int(node.get("level", 0))
            if level <= root_level:
                break
            subtree.append(node)

        out: list[dict[str, str]] = []
        seen_codes: set[str] = set()
        for node in subtree:
            code = str(node.get("code", "")).strip()
            description = str(node.get("description", "")).strip()
            if not code or code in seen_codes:
                continue
            out.append({"code": code, "description": description})
            seen_codes.add(code)
        link_map[equipment_code] = out
    return link_map


def _build_code_description_map(nodes: list[dict[str, Any]]) -> dict[str, str]:
    descriptions: dict[str, str] = {}
    for node in nodes:
        code = str(node.get("code", "")).strip()
        description = str(node.get("description", "")).strip()
        if code and code not in descriptions:
            descriptions[code] = description
    return descriptions


def _register_pdf_font() -> str:
    if PDF_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return PDF_FONT_NAME

    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/ARIAL.TTF"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        Path("/Library/Fonts/Arial.ttf"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont(PDF_FONT_NAME, str(path)))
            return PDF_FONT_NAME
        except Exception:
            continue
    return "Helvetica"


def _wrap_text_to_width(text: str, max_width: float, font_name: str, font_size: int) -> list[str]:
    normalized = " ".join((text or "").split())
    if not normalized:
        return ["-"]

    words = normalized.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if pdfmetrics.stringWidth(trial, font_name, font_size) <= max_width:
            current = trial
            continue

        if current:
            lines.append(current)
            current = ""

        if pdfmetrics.stringWidth(word, font_name, font_size) <= max_width:
            current = word
            continue

        segment = ""
        for char in word:
            part = segment + char
            if pdfmetrics.stringWidth(part, font_name, font_size) <= max_width:
                segment = part
                continue
            if segment:
                lines.append(segment)
            segment = char
        current = segment

    if current:
        lines.append(current)
    return lines or ["-"]


def _collect_record_problem_items(
    record: dict[str, Any],
    problem_by_id: dict[str, dict[str, str]],
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    raw_ids = record.get("problem_ids", [])
    if isinstance(raw_ids, list):
        for raw_id in raw_ids:
            item = problem_by_id.get(str(raw_id))
            if not item:
                continue
            section = str(item.get("section", "")).strip()
            text = f"{item.get('en', '').strip()} / {item.get('ru', '').strip()}".strip(" /")
            key = (section, text)
            if not text or key in seen:
                continue
            seen.add(key)
            out.append({"section": section, "text": text})

    if out:
        return out

    raw_problems = record.get("problems", [])
    if not isinstance(raw_problems, list):
        return out

    for raw in raw_problems:
        raw_text = str(raw).strip()
        if not raw_text:
            continue

        section = ""
        issue = raw_text
        if " | " in raw_text:
            section, issue = raw_text.split(" | ", 1)
        elif "|" in raw_text:
            section, issue = raw_text.split("|", 1)

        section = section.strip()
        issue = issue.strip() or raw_text
        key = (section, issue)
        if key in seen:
            continue
        seen.add(key)
        out.append({"section": section, "text": issue})

    return out


def _build_pdf_problem_lines(
    record: dict[str, Any],
    problem_by_id: dict[str, dict[str, str]],
    font_name: str,
    font_size: int,
    max_width: float,
) -> list[tuple[float, str]]:
    items = _collect_record_problem_items(record, problem_by_id)
    if not items:
        return [(18.0, "-")]

    grouped: dict[str, list[str]] = {}
    for item in items:
        grouped.setdefault(item["section"] or "", []).append(item["text"])

    lines: list[tuple[float, str]] = []
    section_indent = 12.0
    issue_indent = 24.0

    for section, issues in grouped.items():
        if section:
            wrapped = _wrap_text_to_width(section, max_width - section_indent - 6, font_name, font_size)
            lines.append((section_indent, f"- {wrapped[0]}"))
            for extra in wrapped[1:]:
                lines.append((section_indent + 8.0, extra))

        for issue in issues:
            wrapped = _wrap_text_to_width(issue, max_width - issue_indent - 6, font_name, font_size)
            lines.append((issue_indent, f"* {wrapped[0]}"))
            for extra in wrapped[1:]:
                lines.append((issue_indent + 8.0, extra))

    return lines


def _prepare_pdf_image(
    image_path: Path,
    temp_dir: Path,
) -> tuple[Path | None, float, float, bool]:
    if not image_path.exists():
        return None, 0.0, 0.0, False

    if Image is None or ImageOps is None:
        try:
            reader = ImageReader(str(image_path))
            width, height = reader.getSize()
            return image_path, float(width), float(height), False
        except Exception:
            return None, 0.0, 0.0, False

    tmp_path: Path | None = None
    try:
        with Image.open(image_path) as source:
            prepared = ImageOps.exif_transpose(source)
            if prepared.mode not in {"RGB", "L"}:
                prepared = prepared.convert("RGB")
            elif prepared.mode == "L":
                prepared = prepared.convert("RGB")

            if max(prepared.size) > PDF_IMAGE_MAX_SIDE_PX:
                prepared.thumbnail(
                    (PDF_IMAGE_MAX_SIDE_PX, PDF_IMAGE_MAX_SIDE_PX),
                    Image.Resampling.LANCZOS,
                )

            width, height = prepared.size
            tmp_file = tempfile.NamedTemporaryFile(
                prefix="pdf_img_",
                suffix=".jpg",
                delete=False,
                dir=str(temp_dir),
            )
            tmp_path = Path(tmp_file.name)
            tmp_file.close()

            prepared.save(
                tmp_path,
                format="JPEG",
                quality=PDF_IMAGE_JPEG_QUALITY,
                optimize=True,
                progressive=True,
            )
            return tmp_path, float(width), float(height), True
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            reader = ImageReader(str(image_path))
            width, height = reader.getSize()
            return image_path, float(width), float(height), False
        except Exception:
            return None, 0.0, 0.0, False


def _build_pdf_report(
    records: list[dict[str, Any]],
    uploads_dir: Path,
    output_path: Path | None = None,
) -> bytes | None:
    if REPORTLAB_IMPORT_ERROR is not None:
        raise RuntimeError(
            "PDF export is unavailable: install dependency 'reportlab' and restart the app."
        ) from REPORTLAB_IMPORT_ERROR

    font_name = _register_pdf_font()
    buffer: io.BytesIO | None = None
    if output_path is None:
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    else:
        pdf = canvas.Canvas(str(output_path), pagesize=A4, pageCompression=1)

    page_width, page_height = A4
    margin = 34
    content_width = page_width - (margin * 2)
    text_width = content_width - 20
    line_height = 12
    problem_by_id = {item["id"]: item for item in PROBLEM_CATALOG}

    def start_page() -> float:
        top = page_height - margin
        pdf.setFont(font_name, 16)
        pdf.drawString(margin, top, "Punch List Report")
        pdf.setFont(font_name, 9)
        generated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        pdf.drawRightString(page_width - margin, top, f"Generated: {generated_at}")
        pdf.line(margin, top - 6, page_width - margin, top - 6)
        return top - 20

    y = start_page()
    if not records:
        pdf.setFont(font_name, 11)
        pdf.drawString(margin, y, "No records available.")
        pdf.save()
        if buffer is not None:
            return buffer.getvalue()
        return None

    for index, record in enumerate(records, start=1):
        photo_files = list(record.get("photo_files", []))[:4]
        fields_before = [
            ("Date", record.get("created_at", "")),
            ("Location tag", record.get("location_tag", "")),
            ("Equipment", record.get("equipment_unit", "")),
            ("Sensor tag", record.get("equipment_tag", "")),
        ]
        fields_after = [("Additional info", record.get("additional_info", "") or "-")]

        wrapped_before: list[tuple[str, list[str]]] = []
        text_block_height = 0
        for label, value in fields_before:
            prefix = f"{label}: "
            prefix_width = pdfmetrics.stringWidth(prefix, font_name, 9)
            lines = _wrap_text_to_width(str(value), text_width - prefix_width - 2, font_name, 9)
            wrapped_before.append((label, lines))
            text_block_height += len(lines) * line_height

        problem_lines = _build_pdf_problem_lines(record, problem_by_id, font_name, 9, text_width)
        text_block_height += (1 + len(problem_lines)) * line_height

        wrapped_after: list[tuple[str, list[str]]] = []
        for label, value in fields_after:
            prefix = f"{label}: "
            prefix_width = pdfmetrics.stringWidth(prefix, font_name, 9)
            lines = _wrap_text_to_width(str(value), text_width - prefix_width - 2, font_name, 9)
            wrapped_after.append((label, lines))
            text_block_height += len(lines) * line_height

        photo_block_height = 0.0
        photo_gap = 8.0
        thumb_width = 0.0
        thumb_height = 0.0
        if photo_files:
            photo_count = min(len(photo_files), 4)
            available_width = content_width - 20
            thumb_width = (available_width - (photo_gap * (photo_count - 1))) / photo_count
            thumb_height = max(78.0, min(132.0, thumb_width * 0.65))
            photo_block_height = 12 + thumb_height

        card_height = 18 + text_block_height + 8 + photo_block_height + 14
        if y - card_height < margin:
            pdf.showPage()
            y = start_page()

        card_bottom = y - card_height
        pdf.roundRect(margin, card_bottom, content_width, card_height, 6, stroke=1, fill=0)
        cursor = y - 14
        content_x = margin + 10

        pdf.setFont(font_name, 11)
        pdf.drawString(content_x, cursor, f"Record {index} (ID: {record.get('id', '-')})")
        cursor -= 15
        pdf.setFont(font_name, 9)

        for label, lines in wrapped_before:
            label_text = f"{label}: "
            label_width = pdfmetrics.stringWidth(label_text, font_name, 9)
            pdf.drawString(content_x, cursor, label_text + lines[0])
            for extra_line in lines[1:]:
                cursor -= line_height
                pdf.drawString(content_x + label_width, cursor, extra_line)
            cursor -= line_height

        pdf.drawString(content_x, cursor, "Problems:")
        cursor -= line_height
        for indent, line in problem_lines:
            pdf.drawString(content_x + indent, cursor, line)
            cursor -= line_height

        for label, lines in wrapped_after:
            label_text = f"{label}: "
            label_width = pdfmetrics.stringWidth(label_text, font_name, 9)
            pdf.drawString(content_x, cursor, label_text + lines[0])
            for extra_line in lines[1:]:
                cursor -= line_height
                pdf.drawString(content_x + label_width, cursor, extra_line)
            cursor -= line_height

        if photo_files:
            cursor -= 2
            pdf.setFont(font_name, 9)
            pdf.drawString(content_x, cursor, "Photos:")
            cursor -= 10

            for photo_index, filename in enumerate(photo_files):
                box_x = content_x + (photo_index * (thumb_width + photo_gap))
                box_top = cursor
                box_bottom = box_top - thumb_height
                pdf.rect(box_x, box_bottom, thumb_width, thumb_height, stroke=1, fill=0)

                image_path = uploads_dir / filename
                if image_path.exists():
                    prepared_path: Path | None = None
                    cleanup_prepared = False
                    try:
                        prepared_path, img_w, img_h, cleanup_prepared = _prepare_pdf_image(
                            image_path,
                            uploads_dir,
                        )
                        if prepared_path is None or img_w <= 0 or img_h <= 0:
                            raise ValueError("Cannot prepare image for PDF export.")

                        scale = min((thumb_width - 4) / img_w, (thumb_height - 4) / img_h)
                        draw_w = img_w * scale
                        draw_h = img_h * scale
                        draw_x = box_x + ((thumb_width - draw_w) / 2)
                        draw_y = box_bottom + ((thumb_height - draw_h) / 2)
                        pdf.drawImage(
                            str(prepared_path),
                            draw_x,
                            draw_y,
                            draw_w,
                            draw_h,
                            preserveAspectRatio=True,
                            mask="auto",
                        )
                    except Exception:
                        pdf.setFont(font_name, 7)
                        pdf.drawString(box_x + 4, box_bottom + (thumb_height / 2), "Image read error")
                        pdf.setFont(font_name, 9)
                    finally:
                        if cleanup_prepared and prepared_path is not None:
                            try:
                                prepared_path.unlink(missing_ok=True)
                            except OSError:
                                pass
                        if hasattr(ImageReader, "_cache"):
                            try:
                                ImageReader._cache.clear()
                            except Exception:
                                pass
                else:
                    pdf.setFont(font_name, 7)
                    pdf.drawString(box_x + 4, box_bottom + (thumb_height / 2), "Missing file")
                    pdf.setFont(font_name, 9)

        y = card_bottom - 10

    pdf.save()
    if buffer is not None:
        return buffer.getvalue()
    return None


def create_app(
    data_dir: str | Path | None = None,
    structure_file: str | Path | None = None,
) -> Flask:
    app = Flask(__name__)

    base_dir = (Path(data_dir).expanduser() if data_dir else (Path.cwd() / "data")).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir = base_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    tags_path = base_dir / "tags.json"
    records_path = base_dir / "records.json"

    structure_path = Path(structure_file).expanduser().resolve() if structure_file else None
    structure_nodes = _load_structure_nodes(structure_path)
    equipment_options = _equipment_from_structure(structure_nodes) or list(EQUIPMENT_OPTIONS)
    equipment_link_map = _build_equipment_link_map(structure_nodes, equipment_options)
    equipment_link_codes = {code: [item["code"] for item in items] for code, items in equipment_link_map.items()}

    code_description_map = _build_code_description_map(structure_nodes)
    equipment_details = [
        {"code": code, "description": code_description_map.get(code, "")}
        for code in equipment_options
    ]

    problem_map = {problem["id"]: problem for problem in PROBLEM_CATALOG}

    def load_tags() -> list[str]:
        return _dedupe_keep_order(_load_json(tags_path, []))

    def save_tags(tags: list[str]) -> None:
        _save_json(tags_path, _dedupe_keep_order(tags))

    def load_records() -> list[dict[str, Any]]:
        records = _load_json(records_path, [])
        return records if isinstance(records, list) else []

    def save_records(records: list[dict[str, Any]]) -> None:
        _save_json(records_path, records)

    def delete_photo_files(photo_files: list[str]) -> None:
        for filename in photo_files:
            path = uploads_dir / filename
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                continue

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    @app.get("/api/problems")
    def list_problems() -> Response:
        return jsonify({"problems": PROBLEM_CATALOG})

    @app.get("/api/tags")
    def list_tags() -> Response:
        return jsonify({"tags": load_tags()})

    @app.post("/api/tags/upload")
    def upload_tags() -> tuple[Response, int] | Response:
        uploaded = request.files.get("file")
        if not uploaded or not uploaded.filename:
            return jsonify({"error": "Tag list file is required."}), 400

        raw = uploaded.read()
        if not raw:
            return jsonify({"error": "Uploaded file is empty."}), 400

        parsed_tags = _parse_tags(raw.decode("utf-8-sig", errors="replace"))
        if not parsed_tags:
            return jsonify({"error": "No valid tag numbers found in file."}), 400

        save_tags(parsed_tags)
        return jsonify({"count": len(parsed_tags), "tags": parsed_tags})

    @app.get("/api/equipment")
    def list_equipment() -> Response:
        return jsonify(
            {
                "equipment": equipment_options,
                "equipment_details": equipment_details,
            }
        )

    @app.get("/api/equipment/<equipment_code>/linked-tags")
    def list_linked_tags(equipment_code: str) -> tuple[Response, int] | Response:
        if equipment_code not in equipment_options:
            return jsonify({"error": "Equipment not found."}), 404
        return jsonify(
            {
                "equipment": equipment_code,
                "linked_tags": equipment_link_map.get(equipment_code, []),
            }
        )

    @app.get("/api/structure")
    def list_structure() -> Response:
        return jsonify(
            {
                "source": str(structure_path) if structure_path else None,
                "nodes": structure_nodes,
            }
        )

    @app.get("/api/records")
    def list_records() -> Response:
        return jsonify({"records": load_records()})

    @app.delete("/api/records")
    def clear_records() -> Response:
        records = load_records()
        for record in records:
            delete_photo_files(list(record.get("photo_files", [])))
        save_records([])
        return jsonify({"cleared": len(records)})

    @app.delete("/api/records/<record_id>")
    def delete_record(record_id: str) -> tuple[Response, int] | Response:
        records = load_records()
        remaining: list[dict[str, Any]] = []
        deleted: dict[str, Any] | None = None

        for record in records:
            if str(record.get("id", "")) == record_id and deleted is None:
                deleted = record
                continue
            remaining.append(record)

        if deleted is None:
            return jsonify({"error": "Record not found."}), 404

        delete_photo_files(list(deleted.get("photo_files", [])))
        save_records(remaining)
        return jsonify({"deleted_id": record_id, "remaining": len(remaining)})

    @app.get("/uploads/<path:filename>")
    def uploaded_photo(filename: str) -> Response:
        if secure_filename(filename) != filename:
            abort(404)
        return send_from_directory(uploads_dir, filename)

    @app.post("/api/records")
    def create_record() -> tuple[Response, int] | Response:
        location_tag = DEFAULT_LOCATION_TAG

        equipment_unit = (request.form.get("equipment_unit") or "").strip()
        if not equipment_unit:
            return jsonify({"error": "Equipment selection is required."}), 400
        if equipment_unit not in equipment_options:
            return jsonify({"error": "Equipment selection is invalid."}), 400

        unknown_tag = (request.form.get("unknown_tag") or "").lower() in {"1", "true", "yes", "on"}
        equipment_tag = (request.form.get("equipment_tag") or "").strip()
        unknown_tag_text = (request.form.get("unknown_tag_text") or "").strip()

        if unknown_tag:
            if len(unknown_tag_text) > 120:
                return jsonify({"error": "Manual unknown tag is too long (max 120 chars)."}), 400
            equipment_tag = unknown_tag_text or "Unknown / Неизвестно"
        elif not equipment_tag:
            return jsonify({"error": "Equipment/sensor tag is required."}), 400
        else:
            linked_codes = equipment_link_codes.get(equipment_unit, [])
            if linked_codes and equipment_tag not in linked_codes:
                return jsonify(
                    {"error": "Selected sensor/instrument tag is not linked to this equipment."}
                ), 400

        try:
            selected_problem_ids = json.loads(request.form.get("problems", "[]"))
        except json.JSONDecodeError:
            return jsonify({"error": "Problems value must be valid JSON."}), 400
        if not isinstance(selected_problem_ids, list):
            return jsonify({"error": "Problems must be a JSON list."}), 400

        selected_problems = [problem_map[item] for item in selected_problem_ids if item in problem_map]
        if not selected_problems:
            return jsonify({"error": "Select at least one issue from the list."}), 400

        photos = request.files.getlist("photos")
        photo_files: list[str] = []
        for idx, photo in enumerate(photos, start=1):
            if idx > 4:
                break
            if not photo or not photo.filename:
                continue
            safe_name = secure_filename(photo.filename) or f"photo_{idx}.jpg"
            stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            stored = f"{stamp}_{uuid.uuid4().hex[:8]}_{safe_name}"
            photo.save(uploads_dir / stored)
            photo_files.append(stored)

        if not photo_files:
            return jsonify({"error": "Add at least one equipment photo."}), 400

        record = {
            "id": uuid.uuid4().hex[:8],
            "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
            "location_tag": location_tag,
            "equipment_unit": equipment_unit,
            "equipment_tag": equipment_tag,
            "problem_ids": [item["id"] for item in selected_problems],
            "problems": [f"{item['section']} | {item['en']} / {item['ru']}" for item in selected_problems],
            "additional_info": (request.form.get("additional_info") or "").strip(),
            "photo_files": photo_files,
        }

        records = load_records()
        records.append(record)
        save_records(records)
        return jsonify({"record": record}), 201

    @app.get("/download/report.csv")
    def download_csv() -> Response:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Record ID",
                "Created At",
                "Location Tag (TIC)",
                "Equipment",
                "Sensor/Equipment Tag",
                "Problem Description (EN/RU)",
                "Additional Information",
                "Photo Files",
            ]
        )
        for record in load_records():
            writer.writerow(
                [
                    record.get("id", ""),
                    record.get("created_at", ""),
                    record.get("location_tag", ""),
                    record.get("equipment_unit", ""),
                    record.get("equipment_tag", ""),
                    " | ".join(record.get("problems", [])),
                    record.get("additional_info", ""),
                    " | ".join(record.get("photo_files", [])),
                ]
            )

        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=punch_list_report.csv"},
        )

    @app.get("/download/report.pdf")
    def download_pdf() -> Response:
        tmp_file = tempfile.NamedTemporaryFile(
            prefix="punch_list_report_",
            suffix=".pdf",
            delete=False,
            dir=str(base_dir),
        )
        tmp_path = Path(tmp_file.name)
        tmp_file.close()

        try:
            _build_pdf_report(load_records(), uploads_dir, output_path=tmp_path)
        except RuntimeError as exc:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            return Response(str(exc), status=503, mimetype="text/plain; charset=utf-8")

        @after_this_request
        def cleanup_temp_pdf(response: Response) -> Response:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            return response

        return send_file(
            tmp_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="punch_list_report.pdf",
            max_age=0,
            conditional=False,
        )

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Punch list recorder web app")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=8000, help="Bind port")
    parser.add_argument("--data-dir", default=None, help="Path for local data storage")
    parser.add_argument("--structure-file", default=None, help="Path to structure text file")
    parser.add_argument("--debug", action="store_true", help="Run Flask in debug mode")
    args = parser.parse_args()

    structure_file = args.structure_file
    if not structure_file:
        detected = _detect_structure_file()
        structure_file = str(detected) if detected else None

    app = create_app(data_dir=args.data_dir, structure_file=structure_file)
    app.run(host=args.host, port=args.port, debug=args.debug)
