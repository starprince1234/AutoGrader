"""Offline PDF rendering and OCR fallback for scanned or vector-outlined rosters.

This module is invoked *only* when `pypdf` extracts no text layer (e.g., scanned images or
print-to-PDF documents where glyphs were converted into vector curves). Both `pypdfium2`
and `rapidocr-onnxruntime` are imported lazily inside the OCR path so text-based PDFs,
XLSX, XLS, and CSV uploads pay zero startup cost.
"""

from __future__ import annotations

import hashlib
import os
import re
import statistics
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from .table import DocumentMetadata, ParsedRow, RosterParseError, RosterTable

MAX_OCR_PDF_PAGES = 20
OCR_RENDER_SCALE = 3.5
OCR_MAX_DIMENSION = 4096
OCR_DETECTION_MAX_SIDE = 1280

_ID_BOX_RE = re.compile(r"^\d{8,18}$")
_CLIPPED_ZERO_ID_RE = re.compile(r"^(\d{9,12})[COco]$")
_NAME_BOX_RE = re.compile(r"^[\u4e00-\u9fff·•]{2,10}$")
_INLINE_NAME_ID_RE = re.compile(r"^([\u4e00-\u9fff·•]{2,10})(\d{8,18})$")
_NON_NAME_SUBSTRINGS = (
    "选课学生名单",
    "学生名单",
    "综合教务",
    "教务系统",
    "现代软件工程",
    "上课教师",
    "任课教师",
    "课程信息",
    "上课时间",
    "上课地点",
    "双语",
)
_METADATA_HINT_RE = re.compile(r"(?:课程(?:信息)?|上课教师|任课教师|学年)")

_ENGINE_LOCK = threading.Lock()
_OCR_ENGINE: Any | None = None
_OCR_CACHE_LOCK = threading.Lock()
_OCR_TABLE_CACHE: OrderedDict[str, RosterTable] = OrderedDict()
_OCR_CACHE_MAX_ENTRIES = 16


@dataclass(frozen=True)
class OcrBox:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    cx: float
    cy: float
    width: float
    height: float
    text: str


@dataclass(frozen=True)
class CardMatch:
    page: int
    name: str
    student_number: str
    cx: float
    cy: float
    name_y0: float
    height: float


def _get_ocr_engine() -> Any:
    global _OCR_ENGINE
    if _OCR_ENGINE is not None:
        return _OCR_ENGINE
    with _ENGINE_LOCK:
        if _OCR_ENGINE is None:
            from rapidocr_onnxruntime import RapidOCR

            threads = min(os.cpu_count() or 2, 2)
            _OCR_ENGINE = RapidOCR(
                intra_op_num_threads=threads,
                inter_op_num_threads=1,
                rec_batch_num=2,
                det_limit_side_len=960,
            )
        return _OCR_ENGINE


def _render_pdf_pages(content: bytes) -> list[Any]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(content)
    images: list[Any] = []
    try:
        for page in doc:
            try:
                width_pt, height_pt = page.get_size()
                max_pt = max(float(width_pt), float(height_pt), 1.0)
                scale = min(OCR_RENDER_SCALE, OCR_MAX_DIMENSION / max_pt)
                bitmap = page.render(scale=scale)
                try:
                    images.append(bitmap.to_numpy().copy())
                finally:
                    bitmap.close()
            finally:
                page.close()
    finally:
        doc.close()
    return images


def _extract_ocr_boxes_from_images(images: list[Any]) -> list[OcrBox]:
    import cv2

    engine = _get_ocr_engine()
    boxes: list[OcrBox] = []
    for page_index, image in enumerate(images, start=1):
        height, width = image.shape[:2]
        max_side = max(height, width)
        if max_side > OCR_DETECTION_MAX_SIDE:
            det_scale = OCR_DETECTION_MAX_SIDE / float(max_side)
            resized_w = max(1, round(width * det_scale))
            resized_h = max(1, round(height * det_scale))
            work_image = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_AREA)
            inv_scale = 1.0 / det_scale
        else:
            work_image = image
            inv_scale = 1.0

        result, _ = engine(work_image, use_det=True, use_cls=False, use_rec=True)
        if not result:
            continue
        for entry in result:
            if not isinstance(entry, list | tuple) or len(entry) < 2:
                continue
            quad, raw_text = entry[0], entry[1]
            text = str(raw_text).strip()
            if not text or not isinstance(quad, list | tuple) or len(quad) < 4:
                continue
            xs = [float(pt[0]) * inv_scale for pt in quad]
            ys = [float(pt[1]) * inv_scale for pt in quad]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            boxes.append(
                OcrBox(
                    page=page_index,
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    cx=(x0 + x1) / 2.0,
                    cy=(y0 + y1) / 2.0,
                    width=max(x1 - x0, 1.0),
                    height=max(y1 - y0, 1.0),
                    text=text,
                )
            )
    return boxes


def extract_ocr_boxes(content: bytes) -> list[OcrBox]:
    """Render each PDF page to a bounded bitmap and run offline RapidOCR."""
    return _extract_ocr_boxes_from_images(_render_pdf_pages(content))


def _is_candidate_name(text: str) -> bool:
    compact = re.sub(r"\s+", "", text)
    if not _NAME_BOX_RE.match(compact):
        return False
    return not any(word in compact for word in _NON_NAME_SUBSTRINGS)


def _normalize_student_id(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    clipped = _CLIPPED_ZERO_ID_RE.match(compact)
    if clipped:
        # Right-margin clipping can leave the left arc of a trailing '0', which OCR reads as 'C'.
        compact = f"{clipped.group(1)}0"
    if _ID_BOX_RE.match(compact):
        return compact
    return None


def _group_boxes_into_lines(boxes: list[OcrBox]) -> list[str]:
    if not boxes:
        return []
    heights = [box.height for box in boxes]
    median_h = statistics.median(heights) if heights else 16.0
    y_tol = max(median_h * 0.65, 8.0)
    col_gap = max(median_h * 0.8, 12.0)

    sorted_boxes = sorted(boxes, key=lambda b: (b.cy, b.x0))
    rows: list[list[OcrBox]] = []
    row_centers: list[float] = []
    for box in sorted_boxes:
        if rows and abs(box.cy - row_centers[-1]) <= y_tol:
            rows[-1].append(box)
            row_centers[-1] = sum(item.cy for item in rows[-1]) / len(rows[-1])
        else:
            rows.append([box])
            row_centers.append(box.cy)

    lines: list[str] = []
    for row in rows:
        ordered = sorted(row, key=lambda b: b.x0)
        parts: list[str] = [ordered[0].text]
        prev = ordered[0]
        for current in ordered[1:]:
            gap = current.x0 - prev.x1
            sep = "  " if gap >= col_gap else " "
            parts.append(sep + current.text)
            prev = current
        line = "".join(parts).strip()
        if line:
            lines.append(line)
    return lines


def reconstruct_tabular_lines(boxes: list[OcrBox]) -> list[str]:
    """Reconstruct reading-order lines per page for table-based scanned PDFs."""
    pages: dict[int, list[OcrBox]] = {}
    for box in boxes:
        pages.setdefault(box.page, []).append(box)
    lines: list[str] = []
    for page_num in sorted(pages):
        lines.extend(_group_boxes_into_lines(pages[page_num]))
    return lines


def _pair_page_cards(page_boxes: list[OcrBox], *, page_num: int) -> list[CardMatch]:
    id_boxes: list[tuple[int, OcrBox, str]] = []
    name_boxes: list[tuple[int, OcrBox, str]] = []
    inline_matches: list[CardMatch] = []

    for idx, box in enumerate(page_boxes):
        compact = re.sub(r"\s+", "", box.text)
        inline = _INLINE_NAME_ID_RE.match(compact)
        if inline and _is_candidate_name(inline.group(1)):
            inline_matches.append(
                CardMatch(
                    page=page_num,
                    name=inline.group(1),
                    student_number=inline.group(2),
                    cx=box.cx,
                    cy=box.cy,
                    name_y0=box.y0,
                    height=box.height,
                )
            )
            continue
        if _ID_BOX_RE.match(compact):
            id_boxes.append((idx, box, compact))
        elif _is_candidate_name(compact):
            name_boxes.append((idx, box, compact))

    if not name_boxes or not id_boxes:
        return inline_matches

    candidates: list[tuple[float, int, int, CardMatch]] = []
    for name_idx, n_box, name_text in name_boxes:
        max_dy = max(n_box.height * 4.5, 90.0)
        for id_idx, i_box, id_text in id_boxes:
            dy = i_box.cy - n_box.cy
            if i_box.y0 < n_box.y0 or dy <= 0 or dy > max_dy:
                continue
            max_dx = max(i_box.width, n_box.width, 80.0) * 0.9
            dx = abs(i_box.cx - n_box.cx)
            if dx > max_dx:
                continue
            blocked = any(
                other_idx != name_idx
                and n_box.cy < other_box.cy < i_box.cy
                and abs(other_box.cx - (n_box.cx + i_box.cx) / 2.0) <= max_dx
                for other_idx, other_box, _ in name_boxes
            )
            if blocked:
                continue
            score = dx * 2.0 + dy
            candidates.append(
                (
                    score,
                    name_idx,
                    id_idx,
                    CardMatch(
                        page=page_num,
                        name=name_text,
                        student_number=id_text,
                        cx=i_box.cx,
                        cy=i_box.cy,
                        name_y0=n_box.y0,
                        height=n_box.height,
                    ),
                )
            )

    candidates.sort(key=lambda item: item[0])
    used_names: set[int] = set()
    used_ids: set[int] = set()
    paired = list(inline_matches)
    for _, name_idx, id_idx, match in candidates:
        if name_idx in used_names or id_idx in used_ids:
            continue
        used_names.add(name_idx)
        used_ids.add(id_idx)
        paired.append(match)
    return paired


def _tight_ink_crop(sub: Any) -> Any | None:
    import numpy as np

    if sub.size == 0 or sub.shape[0] < 4 or sub.shape[1] < 4:
        return None
    # Dark text ink is near-black (< 140), whereas table grid borders are light gray (~221).
    mask = sub.min(axis=2) < 140
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    pad = 10
    patch = sub[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1].copy()
    patch[patch.min(axis=2) >= 165] = 255
    out = np.full(
        (patch.shape[0] + pad * 2, patch.shape[1] + pad * 2, 3), 255, dtype=np.uint8
    )
    out[pad : pad + patch.shape[0], pad : pad + patch.shape[1]] = patch
    return out


def _pair_cards_via_cell_crops(
    pages: dict[int, list[OcrBox]],
    page_images: list[Any],
) -> tuple[list[CardMatch], bool] | None:
    """Pair candidate name rows using tight per-cell crops when full-page det misses/merges IDs."""
    name_rows_by_page: dict[int, list[list[tuple[OcrBox, str]]]] = {}
    has_multi_col_row = False
    all_rows_for_pitch: list[list[tuple[OcrBox, str]]] = []

    for page_num in sorted(pages):
        cands = [
            (box, re.sub(r"\s+", "", box.text))
            for box in pages[page_num]
            if _is_candidate_name(box.text)
        ]
        if not cands:
            continue
        median_h = statistics.median(b.height for b, _ in cands)
        y_tol = max(median_h * 1.5, 25.0)
        cands.sort(key=lambda item: (item[0].cy, item[0].cx))
        rows: list[list[tuple[OcrBox, str]]] = []
        row_cys: list[float] = []
        for box, clean_name in cands:
            if rows and abs(box.cy - row_cys[-1]) <= y_tol:
                rows[-1].append((box, clean_name))
                row_cys[-1] = sum(b.cy for b, _ in rows[-1]) / len(rows[-1])
            else:
                rows.append([(box, clean_name)])
                row_cys.append(box.cy)
        for row in rows:
            row.sort(key=lambda item: item[0].cx)
            if len(row) >= 2:
                has_multi_col_row = True
                all_rows_for_pitch.append(row)
        name_rows_by_page[page_num] = rows

    if not has_multi_col_row:
        return None

    max_cols = max(len(row) for row in all_rows_for_pitch)
    full_rows = [row for row in all_rows_for_pitch if len(row) == max_cols]
    col_cxs = (
        [statistics.median(row[c][0].cx for row in full_rows) for c in range(max_cols)]
        if full_rows
        else []
    )
    diffs = [b - a for a, b in pairwise(col_cxs) if b > a]
    if not diffs:
        for row in all_rows_for_pitch:
            diffs.extend(
                row[i + 1][0].cx - row[i][0].cx
                for i in range(len(row) - 1)
                if row[i + 1][0].cx > row[i][0].cx
            )
    if not diffs:
        return None
    pitch = statistics.median(diffs)

    engine = _get_ocr_engine()
    matched: list[CardMatch] = []
    for page_num in sorted(name_rows_by_page):
        if page_num - 1 >= len(page_images):
            continue
        image = page_images[page_num - 1]
        img_h, img_w = image.shape[0], image.shape[1]
        for row in name_rows_by_page[page_num]:
            for box, clean_name in row:
                if col_cxs:
                    nearest_cx = min(col_cxs, key=lambda target: abs(target - box.cx))
                    cx = nearest_cx if abs(nearest_cx - box.cx) <= pitch * 0.4 else box.cx
                else:
                    cx = box.cx
                y_start = max(0, int(box.y1 + box.height * 0.12))
                y_end = min(img_h, int(box.y1 + box.height * 1.95))
                x_start = max(0, int(cx - pitch * 0.48))
                x_end = min(img_w, int(cx + pitch * 0.48))
                crop = _tight_ink_crop(image[y_start:y_end, x_start:x_end])
                if crop is None:
                    continue
                rec_res, _ = engine(crop, use_det=False, use_cls=False, use_rec=True)
                if not rec_res or not isinstance(rec_res[0], list | tuple):
                    continue
                normalized_id = _normalize_student_id(str(rec_res[0][0]))
                if normalized_id is None:
                    continue
                matched.append(
                    CardMatch(
                        page=page_num,
                        name=clean_name,
                        student_number=normalized_id,
                        cx=cx,
                        cy=box.cy,
                        name_y0=box.y0,
                        height=box.height,
                    )
                )

    return (matched, True) if matched else None


def reconstruct_card_grid(
    boxes: list[OcrBox],
    *,
    extract_metadata: Callable[[list[list[str]]], DocumentMetadata | None],
    page_images: list[Any] | None = None,
    require_multi_column: bool = True,
) -> RosterTable | None:
    """Pair vertical photo-card grids (`photo -> name -> student_number`) into a RosterTable."""
    pages: dict[int, list[OcrBox]] = {}
    for box in boxes:
        pages.setdefault(box.page, []).append(box)

    all_matches: list[CardMatch] = []
    has_multi_card_row = False

    if page_images is not None:
        crop_result = _pair_cards_via_cell_crops(pages, page_images)
        if crop_result is not None:
            all_matches, has_multi_card_row = crop_result

    if not all_matches:
        for page_num in sorted(pages):
            matches = _pair_page_cards(pages[page_num], page_num=page_num)
            if not matches:
                continue
            median_h = statistics.median(item.height for item in matches)
            y_tol = max(median_h * 1.5, 25.0)
            sorted_matches = sorted(matches, key=lambda item: (item.cy, item.cx))
            visual_rows: list[list[CardMatch]] = []
            row_cys: list[float] = []
            for match in sorted_matches:
                if visual_rows and abs(match.cy - row_cys[-1]) <= y_tol:
                    visual_rows[-1].append(match)
                    row_cys[-1] = sum(m.cy for m in visual_rows[-1]) / len(visual_rows[-1])
                else:
                    visual_rows.append([match])
                    row_cys.append(match.cy)
            if any(len(row) >= 2 for row in visual_rows):
                has_multi_card_row = True
            for row in visual_rows:
                row.sort(key=lambda item: item.cx)
                all_matches.extend(row)

    if not all_matches:
        return None
    if require_multi_column and not has_multi_card_row:
        return None

    page1_boxes = pages.get(1, [])
    page1_cards = [match for match in all_matches if match.page == 1]
    top_card_y = min((m.name_y0 for m in page1_cards), default=float("inf"))
    meta_boxes = [
        box
        for box in page1_boxes
        if box.cy < top_card_y or _METADATA_HINT_RE.search(box.text)
    ]
    meta_lines = [[line] for line in _group_boxes_into_lines(meta_boxes)]
    metadata = extract_metadata(meta_lines) if meta_lines else None

    rows = tuple(
        ParsedRow(
            row_number=index,
            cells={"学号": match.student_number, "姓名": match.name},
        )
        for index, match in enumerate(all_matches, start=1)
    )
    return RosterTable(
        columns=("学号", "姓名"),
        rows=rows,
        blank_rows_excluded=0,
        notes=("extracted via local OCR (card-grid layout)",),
        header_row_number=None,
        metadata=metadata,
    )


def _run_ocr_parse(
    content: bytes,
    *,
    parse_lines: Callable[[list[str]], RosterTable],
    extract_metadata: Callable[[list[list[str]]], DocumentMetadata | None],
) -> RosterTable:
    images = _render_pdf_pages(content)
    boxes = _extract_ocr_boxes_from_images(images)
    if not boxes:
        raise RosterParseError(
            "the PDF contains no extractable text (scanned or image-only PDFs are not supported)"
        )

    card_table = reconstruct_card_grid(
        boxes,
        extract_metadata=extract_metadata,
        page_images=images,
        require_multi_column=True,
    )
    if card_table is not None:
        return card_table

    tabular_lines = reconstruct_tabular_lines(boxes)
    if tabular_lines:
        try:
            table = parse_lines(tabular_lines)
            if table.header_row_number is not None:
                return table
        except RosterParseError:
            pass

    fallback_cards = reconstruct_card_grid(
        boxes,
        extract_metadata=extract_metadata,
        page_images=images,
        require_multi_column=False,
    )
    if fallback_cards is not None:
        return fallback_cards

    if tabular_lines:
        return parse_lines(tabular_lines)

    raise RosterParseError(
        "the PDF contains no extractable roster table (OCR found no valid student entries)"
    )


def parse_pdf_via_ocr(
    content: bytes,
    *,
    page_count: int,
    parse_lines: Callable[[list[str]], RosterTable],
    extract_metadata: Callable[[list[list[str]]], DocumentMetadata | None],
) -> RosterTable:
    """Fallback parser for image-only or vector-outlined PDFs using local RapidOCR."""
    if page_count > MAX_OCR_PDF_PAGES:
        raise RosterParseError(
            f"the scanned PDF has {page_count} pages; the OCR limit is {MAX_OCR_PDF_PAGES}"
        )

    cache_key = hashlib.sha256(content).hexdigest()
    with _OCR_CACHE_LOCK:
        cached = _OCR_TABLE_CACHE.get(cache_key)
        if cached is not None:
            _OCR_TABLE_CACHE.move_to_end(cache_key)
            return cached

    table = _run_ocr_parse(
        content,
        parse_lines=parse_lines,
        extract_metadata=extract_metadata,
    )
    with _OCR_CACHE_LOCK:
        _OCR_TABLE_CACHE[cache_key] = table
        _OCR_TABLE_CACHE.move_to_end(cache_key)
        while len(_OCR_TABLE_CACHE) > _OCR_CACHE_MAX_ENTRIES:
            _OCR_TABLE_CACHE.popitem(last=False)
    return table
