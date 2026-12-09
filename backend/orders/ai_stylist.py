import os
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from as_project.media_utils import resolve_media_url
from catalog.models import Product
from .stylist_engine import (
    extract_image_visual_cues,
    query_groq_stylist,
    smart_fallback,
)

MAX_IMAGE_BASE64_LENGTH = 7_000_000  # ~5MB image size limit


def _get_category_label(product):
    category = getattr(product, "category", None)
    if not category:
        return ""
    if isinstance(category, str):
        return category
    return getattr(category, "name", None) or getattr(category, "title", None) or str(category)


class AIStylistView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle, UserRateThrottle]

    def post(self, request):
        prompt = request.data.get("prompt", "").strip()
        image_base64 = request.data.get("image_base64", "")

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

        catalog = []
        for p in qs.order_by("-id")[:60]:
            raw_img = p.image.url if getattr(p, "image", None) else getattr(p, "image_url", "")
            catalog.append({
                "id": p.id,
                "title": p.title,
                "price": float(p.discount_price or p.price),
                "category": _get_category_label(p),
                "color": getattr(p, "color_name", "Standard") or "Standard",
                "image": resolve_media_url(request, raw_img) if raw_img else "",
            })

        llm_catalog = [
            {k: p[k] for k in ("id", "title", "price", "category", "color")}
            for p in catalog
        ]

        visual_cues = extract_image_visual_cues(image_base64) if image_base64 else ""
        groq_key = os.environ.get("GROQ_API_KEY", "").strip()
        ai_reply, rec_ids = query_groq_stylist(prompt, llm_catalog, visual_cues, groq_key)

        catalog_by_id = {p["id"]: p for p in catalog}
        recommended = [catalog_by_id[pid] for pid in rec_ids if pid in catalog_by_id][:4]

        if ai_reply is None and not recommended:
            fallback_ids = smart_fallback(prompt, catalog)
            recommended = [catalog_by_id[pid] for pid in fallback_ids if pid in catalog_by_id]

        reply_text = ai_reply or "Here are the closest pieces from our collection for your request:"
        return Response({"reply": reply_text, "products": recommended})