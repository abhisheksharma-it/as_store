from django.db import transaction
from django.db.models import Sum
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from .models import Cart, CartItem
from .serializers import CartSerializer


def _normalize_size(raw_size):
    cleaned = str(raw_size or '').strip()
    return cleaned if cleaned else 'Standard'


class CartAPIView(APIView):
    def _get_or_create_cart(self, request):
        if request.user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(user=request.user)
            return cart

        cart_id = request.session.get('cart_id')
        if cart_id:
            cart, _ = Cart.objects.get_or_create(id=cart_id)
            return cart

        cart = Cart.objects.create()
        request.session['cart_id'] = cart.id
        return cart

    def get(self, request):
        cart = self._get_or_create_cart(request)
        serializer = CartSerializer(cart)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request):
        product_id = request.data.get('product_id')
        if not product_id:
            return Response({"error": "Product ID is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            quantity = int(request.data.get('quantity', 1))
        except (ValueError, TypeError):
            return Response({"error": "Invalid quantity format."}, status=status.HTTP_400_BAD_REQUEST)

        if quantity <= 0:
            return Response({"error": "Quantity must be at least 1."}, status=status.HTTP_400_BAD_REQUEST)

        size = _normalize_size(request.data.get('size'))

        try:
            product = Product.objects.select_for_update().get(id=product_id)
        except (Product.DoesNotExist, ValueError, TypeError):
            return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        cart = self._get_or_create_cart(request)

        existing_total = (
            CartItem.objects.filter(cart=cart, product=product)
            .aggregate(total=Sum('quantity'))['total']
            or 0
        )

        if existing_total + quantity > product.stock:
            return Response(
                {"error": f"Only {product.stock} items available in stock across all sizes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            size=size,
            defaults={'quantity': quantity},
        )

        if not created:
            cart_item.quantity += quantity
            cart_item.save(update_fields=['quantity'])

        serializer = CartSerializer(cart)
        return Response({"message": "Added to cart.", "cart": serializer.data}, status=status.HTTP_200_OK)


class CartItemDetailView(APIView):
    def _get_cart(self, request):
        if request.user.is_authenticated:
            return Cart.objects.filter(user=request.user).first()
        cart_id = request.session.get('cart_id')
        if not cart_id:
            return None
        return Cart.objects.filter(id=cart_id).first()

    def _find_cart_item(self, cart, product_id, raw_size):
        qs = CartItem.objects.select_related('product').filter(cart=cart, product_id=product_id)
        if raw_size is not None:
            norm_size = _normalize_size(raw_size)
            item = qs.filter(size=norm_size).first()
            if item or norm_size != 'Standard':
                return item
            return qs.filter(size__isnull=True).first()
        return qs.first()

    @transaction.atomic
    def put(self, request, product_id):
        cart = self._get_cart(request)
        if not cart:
            return Response({"error": "Cart not found."}, status=status.HTTP_404_NOT_FOUND)

        try:
            new_quantity = int(request.data.get('quantity', 1))
        except (ValueError, TypeError):
            return Response({"error": "Invalid quantity format."}, status=status.HTTP_400_BAD_REQUEST)

        cart_item = self._find_cart_item(cart, product_id, request.data.get('size'))
        if not cart_item:
            return Response({"error": "Item not found in cart."}, status=status.HTTP_404_NOT_FOUND)

        product = Product.objects.select_for_update().get(id=cart_item.product_id)

        if new_quantity <= 0:
            cart_item.delete()
            return Response({"message": "Item removed from cart."}, status=status.HTTP_200_OK)

        other_sizes_qty = (
            CartItem.objects.filter(cart=cart, product=product)
            .exclude(id=cart_item.id)
            .aggregate(total=Sum('quantity'))['total']
            or 0
        )

        if other_sizes_qty + new_quantity > product.stock:
            return Response(
                {"error": f"Only {product.stock} items available in stock across all sizes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart_item.quantity = new_quantity
        cart_item.save(update_fields=['quantity'])
        return Response({"message": "Quantity updated."}, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, product_id):
        cart = self._get_cart(request)
        if not cart:
            return Response({"error": "Cart not found."}, status=status.HTTP_404_NOT_FOUND)

        raw_size = request.data.get('size') or request.query_params.get('size')
        item_qs = CartItem.objects.filter(cart=cart, product_id=product_id)

        if raw_size is not None:
            norm_size = _normalize_size(raw_size)
            matched_qs = item_qs.filter(size=norm_size)
            if not matched_qs.exists() and norm_size == 'Standard':
                matched_qs = item_qs.filter(size__isnull=True)
            item_qs = matched_qs

        if not item_qs.exists():
            return Response({"error": "Item not found in cart."}, status=status.HTTP_404_NOT_FOUND)

        item_qs.delete()
        return Response({"message": "Item removed from cart."}, status=status.HTTP_200_OK)


class MergeCartAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def get(self, request):
        session_cart_id = request.session.get('cart_id')
        if not session_cart_id:
            return Response({"message": "No guest cart to merge."}, status=status.HTTP_200_OK)

        try:
            guest_cart = Cart.objects.get(id=session_cart_id, user__isnull=True)
            user_cart, _ = Cart.objects.get_or_create(user=request.user)

            if guest_cart.id != user_cart.id:
                for item in guest_cart.items.select_related('product').all():
                    product = Product.objects.select_for_update().get(id=item.product_id)
                    if product.stock <= 0:
                        continue

                    already_in_cart = (
                        CartItem.objects.filter(cart=user_cart, product=product)
                        .aggregate(total=Sum('quantity'))['total']
                        or 0
                    )
                    remaining = max(0, product.stock - already_in_cart)
                    if remaining <= 0:
                        continue

                    add_qty = min(item.quantity, remaining)
                    norm_size = _normalize_size(item.size)
                    existing_item = CartItem.objects.filter(
                        cart=user_cart, product=product, size=norm_size
                    ).first()

                    if existing_item:
                        existing_item.quantity += add_qty
                        existing_item.save(update_fields=['quantity'])
                    else:
                        CartItem.objects.create(
                            cart=user_cart,
                            product=product,
                            size=norm_size,
                            quantity=add_qty,
                        )

                guest_cart.delete()

            request.session.pop('cart_id', None)
            return Response({"message": "Guest cart merged successfully."}, status=status.HTTP_200_OK)

        except Cart.DoesNotExist:
            request.session.pop('cart_id', None)
            return Response({"error": "Guest cart not found."}, status=status.HTTP_404_NOT_FOUND)