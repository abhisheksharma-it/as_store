from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from cart.models import CartItem
from catalog.models import Category, Department, Product
from .models import Order, ShippingAddress

User = get_user_model()


class EcommerceSecurityAndConcurrencyTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser", email="test@as.com", password="Password123!"
        )
        self.client.force_authenticate(user=self.user)

        self.department = Department.objects.create(name="Clothing")
        self.category = Category.objects.create(
            name="Men",
            department=self.department,
        )
        self.product = Product.objects.create(
            title="Oversized Wool Coat",
            price=Decimal("5999.00"),
            stock=5,
            category=self.category,
            department=self.department,
        )

        valid_fields = {
            f.name
            for f in ShippingAddress._meta.get_fields()
            if getattr(f, "concrete", False) and not getattr(f, "auto_created", False)
        }
        candidate_data = {
            "user": self.user,
            "full_name": "Abhishek Sharma",
            "name": "Abhishek Sharma",
            "phone_number": "9876543210",
            "phone": "9876543210",
            "address": "Mall Road",
            "address_line": "Mall Road",
            "address_line_1": "Mall Road",
            "address_line1": "Mall Road",
            "street": "Mall Road",
            "city": "Shimla",
            "state": "Himachal Pradesh",
            "pincode": "171001",
            "pin_code": "171001",
            "zip_code": "171001",
            "zipcode": "171001",
        }
        addr_kwargs = {k: v for k, v in candidate_data.items() if k in valid_fields}
        self.address = ShippingAddress.objects.create(**addr_kwargs)

    def test_prevent_client_side_price_manipulation(self):
        """Ensure client sending price=1 in payload is still charged true DB price (5999)."""
        payload = {
            "address_id": self.address.id,
            "payment_method": "COD",
            "items": [
                {
                    "product_id": self.product.id,
                    "quantity": 1,
                    "price": 1.00,
                    "size": "L",
                }
            ],
        }
        res = self.client.post("/api/orders/checkout/", payload, format="json")
        self.assertEqual(res.status_code, 201)
        order = Order.objects.get(id=res.data["order"]["id"])
        self.assertEqual(Decimal(str(order.total_amount)), Decimal("5999.00"))

    def test_stock_deduction_and_idempotent_return_restock(self):
        """Verify COD deducts stock and Return Request restores stock exactly once."""
        payload = {
            "address_id": self.address.id,
            "payment_method": "COD",
            "items": [
                {
                    "product_id": self.product.id,
                    "quantity": 2,
                    "price": 5999.00,
                    "size": "M",
                }
            ],
        }
        res = self.client.post("/api/orders/checkout/", payload, format="json")
        self.assertEqual(res.status_code, 201)
        order_id = res.data["order"]["id"]

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

        ret_res = self.client.post(f"/api/orders/return/{order_id}/")
        self.assertEqual(ret_res.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

        dup_res = self.client.post(f"/api/orders/return/{order_id}/")
        self.assertEqual(dup_res.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_checkout_blocks_aggregated_duplicate_product_overselling(self):
        """Reject checkout when combined quantity of same product across sizes exceeds stock."""
        payload = {
            "address_id": self.address.id,
            "payment_method": "COD",
            "items": [
                {"product_id": self.product.id, "quantity": 3, "size": "M"},
                {"product_id": self.product.id, "quantity": 3, "size": "L"},
            ],
        }
        res = self.client.post("/api/orders/checkout/", payload, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_checkout_shipping_fee_below_threshold_and_cod_clears_cart(self):
        """Charge ₹199 shipping below ₹4,999 and clear user cart after COD confirmation."""
        cheap_product = Product.objects.create(
            title="Canvas Tote",
            price=Decimal("1499.00"),
            stock=5,
            category=self.category,
            department=self.department,
        )
        add_res = self.client.post(
            "/api/cart/",
            {"product_id": cheap_product.id, "quantity": 1, "size": "Standard"},
            format="json",
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 1)

        res = self.client.post(
            "/api/orders/checkout/",
            {
                "address_id": self.address.id,
                "payment_method": "COD",
                "items": [{"product_id": cheap_product.id, "quantity": 1, "size": "Standard"}],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        order = Order.objects.get(id=res.data["order"]["id"])
        self.assertEqual(Decimal(str(order.total_amount)), Decimal("1698.00"))
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 0)

        cheap_product.refresh_from_db()
        self.assertEqual(cheap_product.stock, 4)

    def test_checkout_discount_price_and_multi_size_deduction(self):
        """Use discount_price for totals, waive shipping at ₹5,000, and deduct summed stock."""
        discounted = Product.objects.create(
            title="Linen Blazer",
            price=Decimal("3000.00"),
            discount_price=Decimal("2500.00"),
            stock=5,
            category=self.category,
            department=self.department,
        )
        res = self.client.post(
            "/api/orders/checkout/",
            {
                "address_id": self.address.id,
                "payment_method": "COD",
                "items": [
                    {"product_id": discounted.id, "quantity": 1, "size": "M"},
                    {"product_id": discounted.id, "quantity": 1, "size": "L"},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        order = Order.objects.get(id=res.data["order"]["id"])
        self.assertEqual(Decimal(str(order.total_amount)), Decimal("5000.00"))
        self.assertEqual(Decimal(str(order.discount_amount)), Decimal("1000.00"))

        discounted.refresh_from_db()
        self.assertEqual(discounted.stock, 3)

    def test_cart_multi_size_uniqueness_and_aggregated_stock_guard(self):
        """Allow separate cart lines per size while enforcing total stock across sizes."""
        r1 = self.client.post(
            "/api/cart/",
            {"product_id": self.product.id, "quantity": 3, "size": "M"},
            format="json",
        )
        r2 = self.client.post(
            "/api/cart/",
            {"product_id": self.product.id, "quantity": 2, "size": "L"},
            format="json",
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(
            CartItem.objects.filter(cart__user=self.user, product=self.product).count(), 2
        )

        r3 = self.client.post(
            "/api/cart/",
            {"product_id": self.product.id, "quantity": 1, "size": "S"},
            format="json",
        )
        self.assertEqual(r3.status_code, 400)

    def test_latest_products_catalog_endpoint(self):
        """Verify public catalog endpoint returns expected payload structure."""
        res = self.client.get("/api/catalog/latest-products/")
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertEqual(payload.get("status"), "success")
        self.assertIsInstance(payload.get("products"), list)