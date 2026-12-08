"""按毫米版面导出 PNG/SVG；页面原点在左上，所有元素先校验再原子发布。"""
from __future__ import annotations

import math
import os
import uuid
from pathlib import Path
from typing import Any

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import is_color_like
from matplotlib.figure import Figure
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from matplotlib.patches import Rectangle
from PIL import Image

from .analysis import _invalid, _open_layer, _require_input, _resolve_kind
from .errors import MapGISError
from .native_writer import backup_before_replace


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise _invalid(f"{label} must be a finite number") from None
    if not math.isfinite(number) or (positive and number <= 0):
        raise _invalid(f"{label} must be finite" + (" and positive" if positive else ""))
    return number


def _font(text: str) -> dict[str, Any]:
    if text.isascii():
        return {}
    from .chart_generator import _cjk_font, ChartError

    try:
        return {"fontfamily": _cjk_font()}
    except ChartError as exc:
        if exc.code == "ERR_NO_CJK_FONT":
            raise MapGISError(exc.code, str(exc), "Install a supported CJK font before exporting non-ASCII text.") from None
        raise


def layout_export(
    layout: dict,
    output_path: str | Path,
    *,
    format: str = "png",
    dpi: int = 150,
    overwrite: bool = False,
) -> dict[str, Any]:
    if not isinstance(layout, dict):
        raise _invalid("layout must be an object")
    if not isinstance(format, str) or format not in {"png", "svg"}:
        raise _invalid("format must be png or svg")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or dpi <= 0:
        raise _invalid("dpi must be a positive integer")
    if not isinstance(output_path, (str, Path)) or not str(output_path).strip():
        raise _invalid("output_path is required")
    output = Path(output_path).resolve()
    if output.suffix.lower() != "." + format:
        raise _invalid("output_path suffix must match format")
    if not output.parent.is_dir():
        raise _invalid(f"Output parent does not exist: {output.parent}")
    if output.exists() and not overwrite:
        raise MapGISError("ERR_OUTPUT_EXISTS", f"Output already exists: {output}")
    if output.exists() and not output.is_file():
        raise _invalid("output_path must be a regular file")
    page = layout.get("page", {})
    if not isinstance(page, dict):
        raise _invalid("page must be an object")
    size = page.get("size", "A4")
    if size == "A4" or size == "A3":
        width, height = (210.0, 297.0) if size == "A4" else (297.0, 420.0)
    elif size == "custom":
        width = _number(page.get("width_mm"), "page.width_mm")
        height = _number(page.get("height_mm"), "page.height_mm")
        if not (10 <= width <= 2000 and 10 <= height <= 2000):
            raise _invalid("Custom page dimensions must be in 10..2000 mm")
    else:
        raise _invalid("page.size must be A4, A3, or custom")
    if width < 50 or height < 50:
        raise _invalid("Page must be at least 50 x 50 mm")
    margin = _number(page.get("margin_mm", 10.0), "page.margin_mm")
    if margin < 0 or 2 * margin >= min(width, height):
        raise _invalid("page.margin_mm must be non-negative and leave a positive printable area")
    elements = layout.get("elements", [])
    title = layout.get("title", "")
    if not isinstance(elements, list) or not isinstance(title, str):
        raise _invalid("elements must be a list and title must be a string")
    elements = list(elements)
    if title:
        elements.insert(0, dict(type="text", text=title, x_mm=width / 2, y_mm=margin,
                                font_size=16.0, ha="center", va="top"))
    fig = Figure(figsize=(width / 25.4, height / 25.4), dpi=dpi, facecolor="white")
    canvas = FigureCanvasAgg(fig)
    renderer = canvas.get_renderer()
    feature_count = 0
    text_artists = []

    def bounds(label: str, x: float, y: float, w: float, h: float):
        excess = {"left": max(0.0, -x), "top": max(0.0, -y),
                  "right": max(0.0, x + w - width), "bottom": max(0.0, y + h - height)}
        if any(value > 1e-7 for value in excess.values()):
            detail = ", ".join(f"{side} {value:.3f} mm" for side, value in excess.items() if value > 1e-7)
            raise _invalid(f"{label} exceeds page: {detail}")

    def text(label: str, value: str, x: float, y: float, font_size: float = 10,
             ha: str = "left", va: str = "top"):
        if not isinstance(value, str):
            raise _invalid(f"{label}.text must be a string")
        if ha not in {"left", "center", "right"} or va not in {"top", "center", "bottom"}:
            raise _invalid(f"{label} has invalid text alignment")
        artist = fig.text(x / width, 1 - y / height, value, fontsize=font_size,
                          ha=ha, va=va, **_font(value))
        extent = artist.get_window_extent(renderer)
        factor = 25.4 / dpi
        bounds(label, extent.x0 * factor, height - extent.y1 * factor,
               extent.width * factor, extent.height * factor)
        text_artists.append((label, artist))

    temporary = output.parent / f".{output.name}.{uuid.uuid4().hex}.tmp"
    try:
        for i, element in enumerate(elements):
            label = f"element[{i}]"
            if not isinstance(element, dict):
                raise _invalid(f"{label} must be an object")
            kind = element.get("type", "text")
            x = _number(element.get("x_mm", margin), f"{label}.x_mm")
            y = _number(element.get("y_mm", margin), f"{label}.y_mm")
            bounds(label, x, y, 0, 0)
            if kind == "text":
                text(label, element.get("text", ""), x, y,
                     _number(element.get("font_size", 10), f"{label}.font_size", positive=True),
                     element.get("ha", "left"), element.get("va", "top"))
            elif kind == "map_frame":
                w = _number(element.get("width_mm", width - 2 * margin), f"{label}.width_mm", positive=True)
                h = _number(element.get("height_mm", height - 2 * margin), f"{label}.height_mm", positive=True)
                bounds(label, x, y, w, h)
                bbox = element.get("bbox", [0, 0, 1, 1])
                if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                    raise _invalid(f"{label}.bbox must contain four finite numbers")
                xmin, ymin, xmax, ymax = [_number(v, f"{label}.bbox") for v in bbox]
                if xmax <= xmin or ymax <= ymin:
                    raise _invalid(f"{label}.bbox must have increasing bounds")
                paths = element.get("layers", [])
                render = element.get("render_features", True)
                if not isinstance(paths, list) or not isinstance(render, bool):
                    raise _invalid(f"{label}.layers must be a list; render_features must be boolean")
                background = element.get("background", "#FFFFFF")
                if not is_color_like(background):
                    raise _invalid(f"{label}.background is not a valid color")
                ax = fig.add_axes([x / width, 1 - (y + h) / height, w / width, h / height], facecolor=background)
                count = 0
                for j, path in enumerate(paths):
                    source = _require_input(path, f"{label}.layers[{j}]")
                    shape_type, _, _, frame = _open_layer(str(source))
                    layer_kind = _resolve_kind(shape_type, frame)
                    count += len(frame)
                    if render and len(frame):
                        styles = {"point": dict(color="#B22222", markersize=8),
                                  "line": dict(color="#225EA8", linewidth=0.8),
                                  "polygon": dict(facecolor="#C7E9C0", edgecolor="#238B45", linewidth=0.6)}
                        frame.plot(ax=ax, **styles[layer_kind])
                if count == 0:
                    raise MapGISError("ERR_EMPTY_RESULT", f"{label} has no features in its layers")
                feature_count += count
                ax.set_xlim(xmin, xmax)
                ax.set_ylim(ymin, ymax)
                ax.set_aspect("equal")
                ax.set_xticks([])
                ax.set_yticks([])
                if not render:
                    # Internal grid without tick labels extending outside the element.
                    for fraction in (0.25, 0.5, 0.75):
                        ax.axvline(xmin + (xmax - xmin) * fraction, color="0.85", lw=0.5)
                        ax.axhline(ymin + (ymax - ymin) * fraction, color="0.85", lw=0.5)
            elif kind in {"legend", "image"}:
                raw = element.get("image_path" if kind == "legend" else "path")
                if not isinstance(raw, (str, Path)):
                    raise _invalid(f"{label} requires an image path")
                image_path = Path(raw)
                if not image_path.is_file() or image_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}:
                    raise _invalid(f"{label} image must exist and have an image suffix")
                try:
                    with Image.open(image_path) as source_image:
                        image = source_image.convert("RGBA")
                except (OSError, ValueError):
                    raise _invalid(f"{label} image is unreadable") from None
                w = _number(element.get("width_mm", 40.0), f"{label}.width_mm", positive=True)
                h = w * image.height / image.width
                bounds(label, x, y, w, h)
                box = OffsetImage(image, zoom=w / 25.4 * 72 / image.width)
                artist = AnnotationBbox(box, (x / width, 1 - y / height), xycoords=fig.transFigure,
                                       box_alignment=(0, 1), frameon=False, pad=0)
                fig.add_artist(artist)
            elif kind == "scale_bar":
                length = _number(element.get("length_mm", 30), f"{label}.length_mm", positive=True)
                segments = element.get("segments", 4)
                if isinstance(segments, bool) or not isinstance(segments, int) or segments <= 0:
                    raise _invalid(f"{label}.segments must be a positive integer")
                bounds(label, x, y, length, 3)
                for segment in range(segments):
                    fig.add_artist(Rectangle(((x + segment * length / segments) / width, 1 - (y + 3) / height),
                                             length / segments / width, 3 / height,
                                             facecolor="black" if segment % 2 == 0 else "white",
                                             edgecolor="black", linewidth=0.6, transform=fig.transFigure))
                text(label + ".label", element.get("label", ""), x + length / 2, y + 4, 9, "center")
            elif kind == "north_arrow":
                size_mm = _number(element.get("size_mm", 12), f"{label}.size_mm", positive=True)
                bounds(label, x, y, size_mm, size_mm)
                text(label + ".N", "N", x + size_mm / 2, y, 10, "center")
                ax = fig.add_axes([x / width, 1 - (y + size_mm) / height, size_mm / width, size_mm / height])
                ax.set_axis_off()
                ax.annotate("", xy=(0.5, 0.65), xytext=(0.5, 0.05),
                            arrowprops=dict(facecolor="black", width=2, headwidth=7))
            else:
                raise _invalid(f"{label} has unknown type {kind!r}")
        # No tight bounding box: preserve physical page dimensions exactly.
        canvas.draw()
        fig.savefig(temporary, format=format, dpi=dpi, facecolor="white")
        if not temporary.is_file() or not temporary.stat().st_size:
            raise MapGISError("ERR_INTERNAL", "Layout renderer produced an empty file")
        image_size = list(canvas.get_width_height())
        if format == "png":
            with Image.open(temporary) as rendered:
                image_size = list(rendered.size)
        backup = backup_before_replace(output) if output.exists() else None
        os.replace(temporary, output)
        return dict(output_path=str(output), format=format, dpi=dpi, page_mm=[width, height],
                    element_count=len(elements), feature_count=feature_count, warnings=[],
                    image_size=image_size, backup_path=str(backup) if backup else None)
    except MapGISError:
        raise
    except (OSError, RuntimeError) as exc:
        raise MapGISError("ERR_INTERNAL", f"Layout export failed: {exc}") from None
    finally:
        temporary.unlink(missing_ok=True)
        fig.clear()
