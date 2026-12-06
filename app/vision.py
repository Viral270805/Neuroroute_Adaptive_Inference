"""In-memory image validation and live OpenAI vision analysis."""

from __future__ import annotations

import base64
import binascii
import os
import re
from io import BytesIO

from PIL import Image, ImageFilter, ImageStat

from app.models import VisionResult
from app.reference_catalog import match_reference


MAX_IMAGE_BYTES = 8 * 1024 * 1024
DATA_URL = re.compile(r"^data:(image/(?:jpeg|png|webp|gif));base64,([A-Za-z0-9+/=\s]+)$")
SIGNATURES = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/webp": b"RIFF",
    "image/gif": b"GIF8",
}


def validate_image_data_url(data_url: str) -> tuple[str, bytes]:
    """Validate a browser upload before its approved external API request."""
    matched = DATA_URL.fullmatch(data_url)
    if not matched:
        raise ValueError("Upload a PNG, JPEG, WEBP, or GIF image.")
    try:
        raw = base64.b64decode(matched.group(2), validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("The image upload could not be decoded.") from error
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Images must be between 1 byte and 8 MB.")
    if not raw.startswith(SIGNATURES[matched.group(1)]):
        raise ValueError("The uploaded bytes do not match the declared image type.")
    return matched.group(1), raw


def local_visual_diagnostics(raw: bytes, media_type: str, reason: str) -> VisionResult:
    """Perform honest, local pixel-level image diagnostics without external APIs.

    This intentionally reports image properties rather than inventing objects
    or a safety diagnosis. It keeps the upload route usable during a quota
    outage, while the dashboard distinguishes it from live model vision.
    """
    try:
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            rgb = image.convert("RGB")
            sample = rgb.copy()
            sample.thumbnail((160, 160))
            rgb_stats = ImageStat.Stat(sample)
            luminance = sum(rgb_stats.mean) / 3
            contrast = sum(rgb_stats.var) / 3
            edges = sample.convert("L").filter(ImageFilter.FIND_EDGES)
            edge_strength = ImageStat.Stat(edges).mean[0]
            palette = sample.quantize(colors=4).convert("RGB").getcolors(maxcolors=256) or []
            colors = sorted(palette, reverse=True)[:3]
            tone = "balanced" if 85 <= luminance <= 180 else "dark" if luminance < 85 else "bright"
            detail = "high" if edge_strength > 45 else "moderate" if edge_strength > 22 else "low"
            color_summary = ", ".join(f"rgb{color}" for _, color in colors) or "mixed tones"
            match = match_reference(raw) or {"label": None, "confidence": None, "catalog_size": 0}
            if match["label"]:
                reference_note = (
                    f" High-confidence curated-reference match: {match['label']} "
                    f"({int(match['confidence'] * 100)}% visual similarity)."
                )
            elif match["catalog_size"]:
                reference_note = (
                    f" No high-confidence match was found in the {match['catalog_size']}-image curated reference library."
                )
            else:
                reference_note = " No curated reference images have been indexed yet."
            summary = (
                f"Local pixel diagnostics processed this {media_type.replace('image/', '').upper()} image at {width} × {height}px. "
                f"Exposure appears {tone}; contrast is {contrast:.0f}; visual edge detail is {detail}; dominant sampled tones are {color_summary}. "
                "This local fallback confirms image quality and complexity only—it does not identify objects, people, damage, or safety risks."
                f"{reference_note}"
            )
        return VisionResult(
            actual_api_analysis=False,
            provider="local_diagnostics",
            model="Pillow local diagnostics",
            summary=summary,
            notice=f"Live OpenAI vision is unavailable ({reason}). Local pixel diagnostics completed without uploading the image externally.",
            reference_label=match["label"],
            reference_confidence=match["confidence"],
            reference_catalog_size=match["catalog_size"],
        )
    except Exception:
        return VisionResult(
            actual_api_analysis=False,
            provider="unavailable",
            model="Pillow local diagnostics",
            summary="The image could not be decoded for either live or local analysis.",
            notice="Choose a standard PNG, JPEG, WEBP, or non-animated GIF and try again.",
        )


def analyze_image(data_url: str, prompt: str) -> VisionResult:
    """Analyze an upload locally by default; use the OpenAI API only if opted in.

    ``NEUROROUTE_VISION_MODE=openai`` enables the optional paid cloud path.
    The default ``local`` mode is fully free, private, and submission-safe.
    """
    media_type, raw = validate_image_data_url(data_url)
    mode = os.getenv("NEUROROUTE_VISION_MODE", "local").lower()
    if mode != "openai":
        return local_visual_diagnostics(raw, media_type, "local vision mode is active")
    api_key = os.getenv("OPENAI_API_KEY")
    # GPT-4.1 mini supports image inputs through Responses and is a cost-conscious
    # default for a hackathon demo. An owner can override it with an env variable.
    model = os.getenv("NEUROROUTE_VISION_MODEL", "gpt-4.1-mini")
    if not api_key:
        return local_visual_diagnostics(raw, media_type, "OPENAI_API_KEY is not configured")
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model=model,
            instructions=(
                "You are NeuroRoute's vision component. Describe only visible evidence, distinguish observation from uncertainty, "
                "identify potential safety-relevant visual details, and do not claim a diagnosis. Keep your response under 130 words."
            ),
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": data_url, "detail": "low"},
                    ],
                }
            ],
        )
        return VisionResult(
            actual_api_analysis=True,
            provider="openai",
            model=model,
            summary=response.output_text.strip() or "The vision model returned no textual summary.",
            notice="Live OpenAI vision analysis completed. The upload was processed in memory only.",
        )
    except Exception as error:
        error_name = type(error).__name__
        if error_name == "RateLimitError":
            notice = (
                "OpenAI rejected the request because this API project has no available quota or has reached its usage limit. "
                "Add API billing/credits in the OpenAI Platform, wait briefly, restart the server, and try again."
            )
        elif error_name == "AuthenticationError":
            notice = "OpenAI rejected the API key. Create a new project key, set OPENAI_API_KEY again, and restart the server."
        else:
            notice = f"Vision API fallback: {error_name}. Check API key, model access, and network connectivity."
        return local_visual_diagnostics(raw, media_type, notice)
