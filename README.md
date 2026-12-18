# A&S — Full-Stack Luxury E-Commerce Platform

A production-deployed luxury fashion & lifestyle e-commerce platform inspired by minimalist editorial retail aesthetics (H&M / Zara), engineered with **React.js**, **Tailwind CSS v4**, **Django REST Framework**, **PostgreSQL (Neon)**, **Razorpay**, **Cloudinary**, and an **AI Visual Stylist & Lens**.

---

## Live Deployment

| Service | URL |
| :--- | :--- |
| **Live Storefront (Frontend)** | [https://as-store-frontend.onrender.com](https://as-store-frontend.onrender.com) |
| **REST API (Backend)** | [https://as-store-backend.onrender.com](https://as-store-backend.onrender.com) |
| **Swagger API Docs** | [https://as-store-backend.onrender.com/swagger/](https://as-store-backend.onrender.com/swagger/) |
| **ReDoc API Docs** | [https://as-store-backend.onrender.com/redoc/](https://as-store-backend.onrender.com/redoc/) |

> **Reviewer Notes:**
> - **Cold Start:** Hosted on Render Free Tier — the first API request after inactivity may take ~30–50 seconds to wake the backend instance.
> - **Quick Checkout Test:** Register a fresh account directly on the storefront (instant signup, no email gate). At checkout, choose **Razorpay (Test Mode)** and use test UPI ID **`success@razorpay`**, or place an instant **Cash on Delivery (COD)** order.
> - **Curated Catalog:** Populated with curated items across `Ladies`, `Men`, `Kids`, `Home`, and `Beauty` for streamlined portfolio review.

---

## Key Features & Engineering Highlights

- **AI Visual Stylist & Outfit Lens:** Integrated with **Groq API** (`openai/gpt-oss-20b` with `openai/gpt-oss-120b` fallback) and server-side **Pillow (`PIL`) RGB palette extraction** to analyze uploaded outfit photos and return budget-aware, complementary catalog recommendations in strict JSON.
- **Transactional Checkout & Inventory Integrity:** Atomic order creation (`transaction.atomic`) with sorted row-level stock locking (`select_for_update`), per-product quantity aggregation across sizes, server-side `Decimal` pricing and shipping calculation (₹199 under ₹4,999; free at ₹4,999+), Razorpay HMAC signature verification, automatic refund fallback on stock conflict, and post-order cart clearing.
- **Persistent Multi-Size Cart & Wishlist Sync:** Zustand state management synced with PostgreSQL cart/wishlist endpoints, size-aware cart uniqueness `(cart, product, size)`, guest-to-user cart merge on login, unified `discount_price || price` calculations, and idempotent wishlist toggling.
- **JWT Authentication & API Security:** `SimpleJWT` token authentication with automatic frontend `401` logout interceptor, DRF rate throttling on AI endpoints, and environment-isolated secrets.
- **Cloud Media, Docs & CI:** Automated product media delivery via **Cloudinary**, interactive OpenAPI documentation via **drf-yasg (Swagger & ReDoc)**, and automated **GitHub Actions CI** running backend tests and frontend production builds.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React.js (Vite), Tailwind CSS v4, Zustand, React Router, Axios, Lucide React |
| **Backend** | Python, Django, Django REST Framework, SimpleJWT, Gunicorn, Pillow, drf-yasg |
| **Database & Storage** | PostgreSQL (Neon), Cloudinary |
| **Payments & AI** | Razorpay Payment Gateway, Groq API (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`) |
| **Deployment** | Render (Static Site + Python Web Service) |

---

## Local Setup

### 1. Clone the Repository
```bash
git clone [https://github.com/abhisheksharma-it/as_store.git](https://github.com/abhisheksharma-it/as_store.git)
cd as_store
```

### 2. Backend Setup (Django + PostgreSQL)
```bash
cd backend
python -m venv env

# Windows
env\Scripts\activate
# macOS / Linux
source env/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Update `backend/.env` with your PostgreSQL, Cloudinary, Razorpay (Test), and Groq credentials, then run migrations:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Backend runs at `http://127.0.0.1:8000` (Swagger UI at `http://127.0.0.1:8000/swagger/`).

### 3. Frontend Setup (React + Vite)
```bash
cd ../frontend
npm install
cp .env.example .env
npm run dev
```

Update `frontend/.env` with:
- `VITE_API_BASE_URL=http://127.0.0.1:8000` (local Django backend URL)
- `VITE_RAZORPAY_KEY_ID=rzp_test_xxxxxxxx` (Razorpay test key ID for checkout)

Frontend runs at `http://localhost:5173`.

---

## Core API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/accounts/register/` | Register a new customer account |
| `POST` | `/api/token/` | Obtain JWT access & refresh tokens |
| `GET` | `/api/catalog/latest-products/` | Fetch curated storefront products |
| `GET/POST` | `/api/cart/` | Retrieve or add multi-size items to persistent cart |
| `POST` | `/api/wishlist/toggle/` | Idempotent add/remove product from wishlist |
| `POST` | `/api/orders/checkout/` | Create COD / online order with aggregated stock locking |
| `POST` | `/api/orders/payment/initiate/` | Create Razorpay order with server-calculated amount |
| `POST` | `/api/orders/payment/verify/` | Verify Razorpay HMAC signature and finalize order |
| `POST` | `/api/orders/ai-stylist/` | Text & outfit-photo AI stylist recommendations |

---

## Author

**Abhishek Sharma** — [GitHub](https://github.com/abhisheksharma-it) | [Portfolio](https://abhisheksharma.is-a.dev)