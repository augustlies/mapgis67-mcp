from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import textwrap

import matplotlib
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
import numpy as np


CJK_FONTS = ["Microsoft YaHei", "SimHei", "SimSun", "DengXian",
             "Noto Sans CJK SC", "WenQuanYi Zen Hei"]
COMPRESSION_RATIO_THRESHOLD = 20.0
COLORS = {
    "Qhl": "#FFF3B0", "Q": "#FFF3B0", "Qb": "#AD777A",
    "K2l1": "#B5C9AB", "K2t3": "#AFC6AC", "K2t2": "#A2BDA1",
    "K2t1": "#96B697", "K2h3": "#C2B0C7", "K2h2": "#B5A2BF",
    "K2h1": "#A58DB1", "K1e2": "#B5D1B3", "K1d2": "#98BAA0",
    "J1s3": "#ACC8DC", "J1s2": "#96B7D1", "J1s1": "#80A5C2",
    "T3zj2": "#BBA4C8", "T3zj1": "#A98DB8", "D1y": "#BA9677",
    "Qbŝŝ2": "#B98B8B", "Qbŝŝ1": "#AA7E81", "Qbk2": "#B08185",
    "Qbk1": "#9F747A", "Qbŝ2": "#A17477", "Qbŝ1": "#90686F",
    "K@1": "#98BAA0", "K@2": "#AFC6AC", "K@2E@1": "#B7B4BA",
    "J@1": "#96B7D1", "T@3": "#BBA4C8", "S@1": "#B5B7A0",
    "燕山期": "#999999", "-1": "#DDDDDD",
}
COLORS.update({code.replace("ŝ", "S"): color for code, color in list(COLORS.items())})
CONTACT_LABELS = {"conformable": "整合", "disconformable": "平行不整合",
                  "unconformable": "角度不整合"}
_RENDER_LOCK = threading.Lock()


class ChartError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _cjk_font() -> str:
    available = {entry.name for entry in font_manager.fontManager.ttflist}
    for name in CJK_FONTS:
        if name in available:
            return name
    raise ChartError("ERR_NO_CJK_FONT", "No supported CJK font is installed")


def _hatch(lithology: str, warnings: list[str]) -> str:
    for keywords, hatch in [
        (("片岩", "千枚岩", "板岩"), "xx"),
        (("花岗岩", "斑岩", "岩浆岩"), "/\\"),
        (("粉砂岩",), "-"), (("砂砾岩", "砾岩"), "oO"),
        (("灰岩",), "+"), (("泥岩", "页岩"), "|||"),
        (("砂岩",), ".."), (("土", "亚砂土", "浮土"), "...."),
    ]:
        if any(keyword in lithology for keyword in keywords):
            return hatch
    warnings.append(f"No hatch mapping for lithology: {lithology}")
    return ""


def _read_cln(path: Path) -> dict[str, str]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = {}
        for line in text.splitlines():
            match = re.fullmatch(r"\s*([^,;\s=]+)\s*[,;=\s]\s*(#[0-9a-fA-F]{6})\s*", line)
            if match:
                data[match[1]] = match[2]
    if not isinstance(data, dict) or not data:
        raise ValueError("Unsupported CLN format; expected code/color JSON or code,#RRGGBB records")
    for code, color in data.items():
        if not isinstance(code, str) or not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Invalid CLN code/color record")
    return data


def _legend(output: Path, source: str | None, warnings: list[str]):
    directories = [output.parent]
    candidates = []
    if source is not None:
        explicit = Path(source)
        directories.append(explicit.parent)
        candidates.append(explicit)
    for directory in dict.fromkeys(directories):
        candidates.extend(sorted(directory.glob("*.cln")))
        candidates.extend(sorted(directory.glob("*.CLN")))
    for candidate in dict.fromkeys(candidates):
        try:
            if candidate.suffix.lower() != ".cln":
                raise ValueError("Legend source must have a .cln suffix")
            palette = _read_cln(candidate)
            return palette, "cln"
        except (OSError, ValueError, UnicodeError) as exc:
            warnings.append(f"CLN legend unavailable ({candidate}): {exc}")
    if any((directory / "地质图-代号.WT").is_file() for directory in dict.fromkeys(directories)):
        warnings.append("WT legend tier not implemented in v1.3, falling back to hardcoded")
    return {}, "hardcoded"


def _heights(thicknesses: list[float], scale: str, height_mm: float, minimum: float):
    values = np.asarray(thicknesses, dtype=float)
    weights = values / values.max()
    if scale == "compressed":
        weights = np.sqrt(weights)
    heights = height_mm * weights / weights.sum()
    thin = heights < minimum if scale == "proportional" else np.zeros(len(values), dtype=bool)
    if thin.any():
        if minimum * len(values) > height_mm:
            raise ChartError("ERR_INVALID_ARGUMENT", "Minimum visible heights exceed total column height")
        fixed = thin.copy()
        while True:
            remaining = height_mm - minimum * int(fixed.sum())
            heights[fixed] = minimum
            if fixed.all():
                break
            heights[~fixed] = remaining * weights[~fixed] / weights[~fixed].sum()
            newly_fixed = (~fixed) & (heights < minimum)
            if not newly_fixed.any():
                break
            fixed |= newly_fixed
        thin = fixed
    return heights.tolist(), thin.tolist()


def _contact_line(axes, left: float, right: float, top: float, contact: str):
    if contact == "unconformable":
        positions = np.linspace(left, right, 240)
        return axes.plot(positions, top + (1.2 * 25.4 / 72) *
                         np.sin(2 * np.pi * (positions - left) / (3 * 25.4 / 72)),
                         color="black", lw=1.2, zorder=5)[0]
    style = "-" if contact == "conformable" else (0, (4, 2))
    return axes.plot([left, right], [top, top], color="black", linestyle=style, lw=1.2, zorder=5)[0]


def _break(axes, left: float, right: float, center: float):
    positions = np.linspace(left, right, 240)
    wave = 0.18 * np.sin(2 * np.pi * (positions - left) / 2.0)
    gap = 2 * 25.4 / 72
    axes.fill_between(positions, center + wave - gap / 2,
                      center + wave + gap / 2, color="white", zorder=7)
    for offset in (-gap / 2, gap / 2):
        axes.plot(positions, center + wave + offset, color="black", lw=0.7, zorder=8)


def _label_positions(centers: list[float], height: float) -> list[float]:
    gap = min(5.0, height / len(centers))
    positions = []
    for center in centers:
        positions.append(max(center, positions[-1] + gap if positions else gap / 2))
    positions[-1] = min(positions[-1], height - gap / 2)
    for index in range(len(positions) - 2, -1, -1):
        positions[index] = min(positions[index], positions[index + 1] - gap)
    return positions


def _render(layers, output, title, scale, height_mm, minimum, columns, palette, dpi, warnings):
    heights, thin = _heights([float(layer["thickness"]) for layer in layers], scale, height_mm, minimum)
    widths = [("era", "年代地层", 23)] if "era" in columns else []
    widths += [("code", "代号", 24), ("name", "名称", 29), ("column", "柱状图", 12),
               ("thickness", "厚度(m)", 22), ("lithology", "岩性描述", 62)]
    if "contact" in columns:
        widths.append(("contact", "接触关系", 24))
    if "remark" in columns:
        widths.append(("remark", "备注", 32))
    total_width = sum(item[2] for item in widths)
    figure = Figure(figsize=((total_width + 16) / 25.4, (height_mm + 50) / 25.4), dpi=dpi)
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_axes([0, 0, 1, 1])
    axes.set(xlim=(-8, total_width + 8), ylim=(height_mm + 20, -30))
    axes.axis("off")
    axes.text(total_width / 2, -23, title or "综合地层柱状图", ha="center", va="center", fontsize=15)
    axes.text(total_width / 2, -15, "比例尺 1:10000", ha="center", va="center", fontsize=9)
    axes.text(total_width / 2, height_mm + 10,
              "平方根压缩；层高不代表真实厚度" if scale == "compressed" else "薄层最小可见高度及双波浪断口以实际厚度标注为准",
              ha="center", fontsize=8)
    edges = {}
    left = 0
    for key, label, width in widths:
        edges[key] = (left, left + width)
        axes.text(left + width / 2, -4, label, ha="center", va="center", fontsize=9)
        axes.plot([left, left], [-9, height_mm], color="#555555", lw=0.6)
        left += width
    axes.plot([left, left], [-9, height_mm], color="#555555", lw=0.6)
    for boundary in (-9, 0, height_mm):
        axes.plot([0, total_width], [boundary, boundary], color="#555555", lw=0.6)
    code_left, _ = edges["code"]
    _, name_right = edges["name"]
    axes.text((code_left + name_right) / 2, -11, "岩石地层", ha="center", fontsize=9)
    centers = []
    top = 0.0
    for height in heights:
        centers.append(top + height / 2)
        top += height
    label_y = _label_positions(centers, height_mm)
    labels = []
    contact_counts = dict.fromkeys(CONTACT_LABELS, 0)
    breaks = 0
    top = 0.0
    column_left, column_right = edges["column"]
    for index, (layer, height) in enumerate(zip(layers, heights)):
        code = layer["code"]
        color = layer.get("color") or palette.get(code) or COLORS.get(code)
        if color is None:
            color = "#DDDDDD"
            warnings.append(f"No color mapping for code: {code}; using gray")
        if code not in palette and palette and not layer.get("color"):
            warnings.append(f"CLN missing code {code}; using hardcoded color")
        hatch = layer.get("hatch")
        if hatch is None:
            hatch = _hatch(layer["lithology"], warnings)
        axes.add_patch(Rectangle((column_left, top), 12, height, facecolor=color,
                                 edgecolor="#444444", linewidth=0, hatch=hatch))
        contact = layer.get("contact", "conformable")
        if index:
            _contact_line(axes, column_left, column_right, top, contact)
            contact_counts[contact] += 1
            previous = heights[index - 1]
            current = height
            if max(previous, current) / min(previous, current) > COMPRESSION_RATIO_THRESHOLD:
                _break(axes, column_left, column_right, top)
                breaks += 1
                warnings.append(f"Double-wave break at boundary above layer {index + 1}: drawn height ratio > 20")
        if thin[index]:
            _break(axes, column_left, column_right, top + height / 2)
            breaks += 1
            warnings.append(f"Double-wave break in layer {index + 1}: raised to minimum {minimum:g} mm")
        thickness_label = ("> " if layer.get("thickness_is_lower_bound", False) else "") + str(layer["thickness"])
        labels.append(thickness_label)
        if abs(label_y[index] - centers[index]) > 0.1:
            axes.plot([column_right, column_right + 2], [centers[index], label_y[index]],
                      color="#777777", lw=0.4)
        for key, _, width in widths:
            if key == "column":
                continue
            value = thickness_label if key == "thickness" else str(layer.get(key, ""))
            if key == "contact":
                value = CONTACT_LABELS[contact]
            if code in {"-1", "燕山期"} and key == "name":
                value += "（非地层）"
            wrap_width = max(5, int(width / 2.5))
            value = "\n".join(textwrap.wrap(value, width=wrap_width))
            axes.text(sum(edges[key]) / 2, label_y[index], value, ha="center", va="center",
                      fontsize=7.5, linespacing=1.0)
        if code in {"-1", "燕山期"}:
            warnings.append(f"Non-stratigraphic unit displayed in gray: {code} (非地层)")
        top += height
    canvas.draw()
    figure.savefig(output, format="png", dpi=dpi)
    return {"image_size": list(canvas.get_width_height()), "layer_heights_mm": heights,
            "thickness_labels": labels, "contact_counts": contact_counts, "breaks": breaks,
            "columns": [key for key, _, _ in widths if key != "column"]}


def generate_layer_chart(
    layers: list[dict], output_path: str, title: str = "", scale: str = "proportional",
    total_height_cm: float = 20.0, min_visible_mm: float = 0.8,
    columns: list[str] | None = None, legend_source: str | None = None,
    overwrite: bool = False, dpi: int = 150,
) -> dict:
    result = {"status": "failed", "output_path": str(output_path), "layer_count": 0,
              "image_size": [], "scale": scale, "legend_source": "hardcoded",
              "warnings": [], "error": None}
    staged = None
    backup_staged = None
    try:
        if not isinstance(layers, list) or not layers:
            raise ChartError("ERR_EMPTY_LAYERS", "layers must be a nonempty list")
        result["layer_count"] = len(layers)
        if len(layers) > 200:
            raise ChartError("ERR_TOO_MANY_LAYERS", "At most 200 layers are supported")
        for index, layer in enumerate(layers):
            if not isinstance(layer, dict) or any(not isinstance(layer.get(key), str) or not layer[key].strip()
                                                  for key in ("code", "name", "lithology")):
                raise ChartError("ERR_INVALID_LAYER", f"Layer {index + 1} requires code, name and lithology")
            thickness = layer.get("thickness")
            if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) or thickness <= 0:
                raise ChartError("ERR_INVALID_THICKNESS", f"Layer {index + 1} thickness must be finite and positive")
            if layer.get("contact", "conformable") not in tuple(CONTACT_LABELS):
                raise ChartError("ERR_INVALID_CONTACT", f"Layer {index + 1} has an invalid contact")
            if not isinstance(layer.get("thickness_is_lower_bound", False), bool):
                raise ChartError("ERR_INVALID_LAYER", "thickness_is_lower_bound must be boolean")
            if layer.get("color") is not None and (not isinstance(layer["color"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", layer["color"])):
                raise ChartError("ERR_INVALID_LAYER", "color must be #RRGGBB")
            if layer.get("hatch") is not None and (not isinstance(layer["hatch"], str) or any(char not in "-+xoO.*/\\|" for char in layer["hatch"])):
                raise ChartError("ERR_INVALID_LAYER", "Invalid hatch characters")
        if scale not in ("proportional", "compressed"):
            raise ChartError("ERR_INVALID_SCALE", "scale must be proportional or compressed")
        if columns is not None and (not isinstance(columns, list) or any(item not in ("era", "contact", "remark") for item in columns)):
            raise ChartError("ERR_UNKNOWN_COLUMN", "Unknown optional column")
        for value in (total_height_cm, min_visible_mm):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ChartError("ERR_INVALID_ARGUMENT", "Chart dimensions must be finite and positive")
        if isinstance(dpi, bool) or not isinstance(dpi, int) or dpi <= 0:
            raise ChartError("ERR_INVALID_ARGUMENT", "dpi must be a positive integer")
        if not isinstance(output_path, (str, Path)) or not str(output_path) or Path(output_path).suffix.lower() != ".png":
            raise ChartError("ERR_INVALID_OUTPUT", "Output must be a .png file")
        output = Path(output_path)
        if not output.parent.is_dir():
            raise ChartError("ERR_OUTPUT_DIR_MISSING", "Output directory does not exist")
        if output.exists() and not overwrite:
            raise ChartError("ERR_OUTPUT_EXISTS", "Output already exists")
        if output.is_symlink() or (output.exists() and not output.is_file()):
            raise ChartError("ERR_INVALID_OUTPUT", "Output must be a regular file")
        font = _cjk_font()
        palette, selected = _legend(output, legend_source, result["warnings"])
        result["legend_source"] = selected
        descriptor, filename = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
        os.close(descriptor)
        staged = Path(filename)
        with _RENDER_LOCK, matplotlib.rc_context({"font.sans-serif": [font, *[name for name in CJK_FONTS if name != font], "DejaVu Sans"],
                                                "axes.unicode_minus": False}):
            details = _render(layers, staged, title, scale, total_height_cm * 10, min_visible_mm,
                              columns or [], palette, dpi, result["warnings"])
            if output.exists():
                if not overwrite:
                    raise ChartError("ERR_OUTPUT_EXISTS", "Output appeared during rendering")
                backup = output.with_name(output.name + ".bak")
                descriptor, filename = tempfile.mkstemp(prefix=f".{backup.name}.", suffix=".tmp", dir=output.parent)
                os.close(descriptor)
                backup_staged = Path(filename)
                shutil.copyfile(output, backup_staged)
                os.replace(backup_staged, backup)
                result["backup_path"] = str(backup)
            os.replace(staged, output)
            result.update(details, status="success")
    except ChartError as exc:
        result["error"] = {"code": exc.code, "message": str(exc)}
    except Exception as exc:
        result["error"] = {"code": "ERR_CHART_GENERATION", "message": str(exc)}
    finally:
        for temporary in (staged, backup_staged):
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return result
