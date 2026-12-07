import json
import os
import re
import urllib.error
import urllib.request

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from as_project.media_utils import resolve_media_url
from catalog.models import Product

MAX_IMAGE_BASE64_LENGTH = 7_000_000  # ~5MB image size limit
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_ENDPOINT = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
)


def _get_category_label(product):
    category = getattr(product, "category", None)
    if not category:
        return ""
    if isinstance(category, str):
        return category
    return (
        getattr(category, "name", None)
        or getattr(category, "title", None)
        or str(category)
    )


def _extract_max_budget(prompt):
    match = re.search(
        r"(?:under|below|max|less\s+than)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)",
        prompt or "",
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _smart_fallback(prompt, catalog):
    max_budget = _extract_max_budget(prompt)
    pool = (
        [p for p in catalog if p["price"] <= max_budget]
        if max_budget is not None
        else catalog
    ) or catalog

    stop_words = {
        "the", "for", "and", "with", "under", "below", "outfit",
        "show", "find", "me", "some", "best", "trending", "look",
    }
    tokens = [
        w for w in re.findall(r"[a-zA-Z]{3,}", (prompt or "").lower())
        if w not in stop_words
    ]

    def score(item):
        haystack = f"{item['title']} {item['category']} {item['color']}".lower()
        return sum(1 for t in tokens if t in haystack)

    ranked = sorted(pool, key=lambda item: (-score(item), item["price"]))
    return [item["id"] for item in ranked[:3]]


class AIStylistView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle, UserRateThrottle]

    def post(self, request):
        prompt = request.data.get("prompt", "").strip()
        image_base64 = request.data.get("image_base64", "")
        mime_type = request.data.get("mime_type", "image/jpeg")

        if not prompt and not image_base64:
            return Response({"error": "Prompt or outfit image is required."}, status=400)

        if image_base64 and len(image_base64) > MAX_IMAGE_BASE64_LENGTH:
            return Response({"error": "Uploaded image is too large (max 5MB)."}, status=400)

        qs = Product.objects.filter(stock__gt=0)
        try:
            if Product._meta.get_field("category").is_relation:
                qs = qs.select_related("category")
        except Exception:
            pass

        products = qs.order_by("-id")[:60]
        catalog = []
        for p in products:
            raw_img = p.image.url if getattr(p, "image", None) else getattr(p, "image_url", "")
            effective_price = float(p.discount_price or p.price)
            catalog.append({
                "id": p.id,
                "title": p.title,
                "price": effective_price,
                "category": _get_category_label(p),
                "color": getattr(p, "color_name", "Standard") or "Standard",
                "image": resolve_media_url(request, raw_img) if raw_img else "",
            })

        llm_catalog = [
            {
                "id": p["id"],
                "title": p["title"],
                "price": p["price"],
                "category": p["category"],
                "color": p["color"],
            }
            for p in catalog
        ]

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        reply_text = "Here are the closest pieces from our collection for your request:"
        rec_ids = []

        if api_key and api_key != "your_gemini_api_key_here":
            try:
                sys_prompt = (
                    "You are the luxury AI Visual Stylist for A&S Store (minimalist, editorial tone). "
                    "Analyze the user's text, budget constraints, and/or uploaded photo, then select "
                    "1 to 4 strictly matching items from this Catalog JSON: "
                    f"{json.dumps(llm_catalog)}. "
                    'Return strictly valid JSON: {"reply": "1-2 concise sentences", "product_ids": [1, 2]}'
                )
                parts = [
                    {
                        "text": (
                            f"{sys_prompt}\nUser Request: "
                            f"{prompt or 'Find matching pieces for this photo.'}"
                        )
                    }
                ]
                if image_base64:
                    parts.append({"inlineData": {"mimeType": mime_type, "data": image_base64}})

                payload = {
                    "contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"responseMimeType": "application/json"},
                }
                req = urllib.request.Request(
                    GEMINI_ENDPOINT,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": api_key,
                    },
                )
                with urllib.request.urlopen(req, timeout=25) as res:
                    result = json.loads(res.read().decode("utf-8"))
                    raw_text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
                    raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text)
                    ai_json = json.loads(raw_text)
                    if isinstance(ai_json, dict):
                        reply_text = ai_json.get("reply") or reply_text
                        for pid in ai_json.get("product_ids", []):
                            try:
                                rec_ids.append(int(pid))
                            except (TypeError, ValueError):
                                pass
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                print(f"Multimodal AI HTTP {e.code}: {err_body}")
            except Exception as e:
                print("Multimodal AI Fallback:", repr(e))
        else:
            print("Multimodal AI Warning: GEMINI_API_KEY is not configured in environment.")

        catalog_by_id = {p["id"]: p for p in catalog}
        recommended = [catalog_by_id[pid] for pid in rec_ids if pid in catalog_by_id][:4]

        if not recommended:
            fallback_ids = _smart_fallback(prompt, catalog)
            recommended = [catalog_by_id[pid] for pid in fallback_ids if pid in catalog_by_id]

        return Response({"reply": reply_text, "products": recommended})