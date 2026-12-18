import base64
import json
import logging
import os
import re
import urllib.error
import urllib.request
from collections import Counter
from io import BytesIO

try:
    from PIL import Image
except ImportError:
    Image = None

logger = logging.getLogger(__name__)

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = [
    os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b"),
    "openai/gpt-oss-120b",
]


def _classify_rgb(r, g, b):
    brightness = (r + g + b) / 3
    spread = max(r, g, b) - min(r, g, b)

    if brightness < 45:
        return "Black"
    if brightness > 225 and spread < 25:
        return "White"
    if spread < 22:
        return "Charcoal" if brightness < 110 else "Grey"
    if r > 180 and g > 160 and b > 125:
        return "Beige/Cream"
    if r > g > b and brightness < 150:
        return "Brown/Earth"
    if b >= r and b >= g:
        return "Navy" if brightness < 110 else "Blue"
    if g >= r and g >= b:
        return "Olive/Green"
    if r > g and r > b:
        return "Burgundy/Red" if brightness < 130 else "Blush/Coral"
    return "Neutral"


def extract_image_visual_cues(image_base64):
    if not image_base64 or Image is None:
        return ""

    try:
        raw_b64 = image_base64.split(",", 1)[-1]
        img = Image.open(BytesIO(base64.b64decode(raw_b64))).convert("RGB")
        img.thumbnail((64, 64))
        pixels = list(img.getdata())
        if not pixels:
            return ""

        color_counts = Counter(_classify_rgb(r, g, b) for r, g, b in pixels)
        top_colors = [c for c, _ in color_counts.most_common(3)]
        avg_luma = sum((r + g + b) / 3 for r, g, b in pixels) / len(pixels)
        tone = (
            "dark high-contrast"
            if avg_luma < 85
            else "light minimalist"
            if avg_luma > 175
            else "balanced editorial neutral"
        )
        return (
            f"Uploaded outfit photo visual cues -> Dominant colors: {', '.join(top_colors)}; "
            f"Overall palette tone: {tone}."
        )
    except Exception as exc:
        logger.warning("Visual cue extraction skipped: %r", exc)
        return ""


def _parse_ai_json(raw_text):
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text or "", flags=re.DOTALL).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return None, []

    parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        return None, []

    reply = parsed.get("reply")
    rec_ids = []
    for pid in parsed.get("product_ids", []):
        try:
            rec_ids.append(int(pid))
        except (TypeError, ValueError):
            pass
    return reply, rec_ids


def query_groq_stylist(prompt, llm_catalog, visual_cues, api_key):
    if not api_key:
        logger.warning("GROQ_API_KEY is not configured.")
        return None, []

    system_msg = (
        "You are the luxury AI Visual Stylist for A&S Store (minimalist, editorial tone like H&M/Zara). "
        "Match the user's request, budget constraints, category intent, and any visual color cues "
        f"against this live Catalog JSON: {json.dumps(llm_catalog)}. "
        "Rules: "
        "1) If an exact color match isn't available for an outfit photo, recommend 1-3 complementary or "
        "contrast apparel/fragrance pieces from the catalog that pair well with the palette. "
        "2) Never recommend Home/Decor items (like cushions) for clothing/outfit queries unless asked. "
        "3) Always reference only the product_ids you return. "
        'Respond strictly as valid JSON: {"reply": "1-2 concise styling sentences", "product_ids": [1, 2]}'
    )
    user_parts = [prompt or "Find matching or complementary apparel pieces for this uploaded outfit."]
    if visual_cues:
        user_parts.append(visual_cues)

    for model in dict.fromkeys(GROQ_MODELS):
        payload = {
            "model": model,
            "temperature": 0.3,
            "max_completion_tokens": 1024,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": "\n".join(user_parts)},
            ],
        }
        req = urllib.request.Request(
            GROQ_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as res:
                data = json.loads(res.read().decode("utf-8"))
                content = data["choices"][0]["message"].get("content") or ""
                reply, rec_ids = _parse_ai_json(content)
                if reply or rec_ids:
                    return reply, rec_ids
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            logger.error("Groq AI HTTP %s (%s): %s", exc.code, model, err_body)
        except Exception as exc:
            logger.error("Groq AI Error (%s): %r", model, exc)

    return None, []


def smart_fallback(prompt, catalog):
    match = re.search(
        r"(?:under|below|max|less\s+than)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)",
        prompt or "",
        flags=re.IGNORECASE,
    )
    max_budget = float(match.group(1).replace(",", "")) if match else None
    pool = [p for p in catalog if max_budget is None or p["price"] <= max_budget] or catalog

    stop_words = {
        "the", "for", "and", "with", "under", "below", "outfit",
        "show", "find", "me", "some", "best", "trending", "look",
    }
    tokens = [w for w in re.findall(r"[a-zA-Z]{3,}", (prompt or "").lower()) if w not in stop_words]

    def score(item):
        haystack = f"{item['title']} {item['category']} {item['color']}".lower()
        return sum(1 for t in tokens if t in haystack)

    ranked = sorted(pool, key=lambda item: (-score(item), item["price"]))
    return [item["id"] for item in ranked[:3]]