from django.db import IntegrityError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import Product
from .models import Wishlist
from .serializers import WishlistSerializer


class WishlistViewSet(viewsets.ModelViewSet):
    serializer_class = WishlistSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Wishlist.objects.filter(user=self.request.user).select_related("product")

    def perform_create(self, serializer):
        try:
            serializer.save(user=self.request.user)
        except IntegrityError:
            raise ValidationError({"message": "This product is already in your wishlist."})

    @action(detail=False, methods=["post"])
    def toggle(self, request):
        raw_product_id = request.data.get("product_id")
        if raw_product_id in (None, ""):
            return Response(
                {"error": "product_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            product_id = int(raw_product_id)
        except (TypeError, ValueError):
            return Response(
                {"error": "product_id must be a valid integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not Product.objects.filter(id=product_id).exists():
            return Response(
                {"error": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        wishlist_item = Wishlist.objects.filter(
            user=request.user,
            product_id=product_id,
        ).first()

        if wishlist_item:
            wishlist_item.delete()
            return Response(
                {"message": "Removed from wishlist", "status": "removed"},
                status=status.HTTP_200_OK,
            )

        try:
            _, created = Wishlist.objects.get_or_create(
                user=request.user,
                product_id=product_id,
            )
        except IntegrityError:
            created = False

        if created:
            return Response(
                {"message": "Added to wishlist", "status": "added"},
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"message": "Already in wishlist", "status": "added"},
            status=status.HTTP_200_OK,
        )