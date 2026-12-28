from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageEnhance

from tools.registry import register_tool


def _tool_schema(props: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def image_crop(parameters: dict, **ctx) -> str:
    src = str(parameters.get("source") or "").strip()
    if not src:
        return "No source image was provided for cropping."
    img = Image.open(src)
    left, top, right, bottom = [int(x) for x in parameters.get("box", [0, 0, img.width, img.height])]
    crop = img.crop((left, top, right, bottom))
    out = str(parameters.get("output") or src.replace(".png", "_crop.png"))
    crop.save(out)
    return json.dumps({"status": "cropped", "source": src, "output": out}, ensure_ascii=False)


def image_resize(parameters: dict, **ctx) -> str:
    src = str(parameters.get("source") or "").strip()
    if not src:
        return "No source image was provided for resizing."
    img = Image.open(src)
    w = int(parameters.get("width") or img.width)
    h = int(parameters.get("height") or img.height)
    resized = img.resize((w, h), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
    out = str(parameters.get("output") or src.replace(".png", "_resized.png"))
    resized.save(out)
    return json.dumps({"status": "resized", "source": src, "output": out, "size": [w, h]}, ensure_ascii=False)


def image_rotate(parameters: dict, **ctx) -> str:
    src = str(parameters.get("source") or "").strip()
    angle = float(parameters.get("angle", 90))
    if not src:
        return "No source image was provided for rotation."
    img = Image.open(src)
    out = str(parameters.get("output") or src.replace(".png", "_rotated.png"))
    img.rotate(angle, expand=True).save(out)
    return json.dumps({"status": "rotated", "source": src, "output": out, "angle": angle}, ensure_ascii=False)


def image_convert(parameters: dict, **ctx) -> str:
    src = str(parameters.get("source") or "").strip()
    fmt = str(parameters.get("format") or "PNG").upper()
    if not src:
        return "No source image was provided for conversion."
    img = Image.open(src)
    out = str(parameters.get("output") or src.rsplit(".", 1)[0] + f".{fmt.lower()}")
    img.save(out, format=fmt)
    return json.dumps({"status": "converted", "source": src, "output": out, "format": fmt}, ensure_ascii=False)


def image_filter(parameters: dict, **ctx) -> str:
    src = str(parameters.get("source") or "").strip()
    filter_name = str(parameters.get("filter") or "contrast").lower()
    if not src:
        return "No source image was provided for filtering."
    img = Image.open(src)
    factor = float(parameters.get("factor", 1.5))
    if filter_name == "brightness":
        img = ImageEnhance.Brightness(img).enhance(factor)
    elif filter_name == "contrast":
        img = ImageEnhance.Contrast(img).enhance(factor)
    else:
        img = ImageEnhance.Color(img).enhance(factor)
    out = str(parameters.get("output") or src.replace(".png", f"_{filter_name}.png"))
    img.save(out)
    return json.dumps({"status": "filtered", "source": src, "output": out, "filter": filter_name}, ensure_ascii=False)


register_tool(
    name="image_crop",
    category="image",
    operation="image_crop",
    description="Crop an image to a selected region and save a new version without overwriting the original.",
    input_schema=_tool_schema({
        "source": {"type": "STRING", "description": "Source image path"},
        "box": {"type": "ARRAY", "items": {"type": "INTEGER"}, "description": "Crop box [left, top, right, bottom]"},
        "output": {"type": "STRING", "description": "Destination image path"},
    }, ["source"]),
    output_schema={"type": "OBJECT", "properties": {"output": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_crop,
)

register_tool(
    name="image_resize",
    category="image",
    operation="image_resize",
    description="Resize an image to a target width and height.",
    input_schema=_tool_schema({
        "source": {"type": "STRING", "description": "Source image path"},
        "width": {"type": "INTEGER", "description": "New width"},
        "height": {"type": "INTEGER", "description": "New height"},
        "output": {"type": "STRING", "description": "Destination image path"},
    }, ["source"]),
    output_schema={"type": "OBJECT", "properties": {"output": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_resize,
)

register_tool(
    name="image_rotate",
    category="image",
    operation="image_rotate",
    description="Rotate an image by a set angle while preserving a clean output file.",
    input_schema=_tool_schema({
        "source": {"type": "STRING", "description": "Source image path"},
        "angle": {"type": "NUMBER", "description": "Rotation angle in degrees"},
        "output": {"type": "STRING", "description": "Destination image path"},
    }, ["source"]),
    output_schema={"type": "OBJECT", "properties": {"output": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_rotate,
)

register_tool(
    name="image_convert",
    category="image",
    operation="image_convert",
    description="Convert an image into another format such as PNG, JPG, or WEBP.",
    input_schema=_tool_schema({
        "source": {"type": "STRING", "description": "Source image path"},
        "format": {"type": "STRING", "description": "Target format, e.g. PNG or JPG"},
        "output": {"type": "STRING", "description": "Destination image path"},
    }, ["source"]),
    output_schema={"type": "OBJECT", "properties": {"output": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_convert,
)

register_tool(
    name="image_filter",
    category="image",
    operation="image_filter",
    description="Apply a basic enhancement filter like brightness, contrast, or color adjustment.",
    input_schema=_tool_schema({
        "source": {"type": "STRING", "description": "Source image path"},
        "filter": {"type": "STRING", "description": "Filter name: brightness, contrast, or color"},
        "factor": {"type": "NUMBER", "description": "Enhancement multiplier"},
        "output": {"type": "STRING", "description": "Destination image path"},
    }, ["source"]),
    output_schema={"type": "OBJECT", "properties": {"output": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_filter,
)
