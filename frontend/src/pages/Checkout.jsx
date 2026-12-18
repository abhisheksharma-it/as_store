import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useCartStore } from '../store/cartStore';
import { calculateShippingFee, getEffectivePrice } from '../utils/pricing';
import CheckoutSummary from '../components/ui/CheckoutSummary';
import api from '../api';

const Checkout = () => {
  const navigate = useNavigate();
  const { cart, clearCart, fetchCart } = useCartStore();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [savedAddresses, setSavedAddresses] = useState([]);
  const [selectedAddressId, setSelectedAddressId] = useState(null);
  const [isAddingNew, setIsAddingNew] = useState(false);
  const [manualAddress, setManualAddress] = useState({
    full_name: '',
    address_line: '',
    city: '',
    state: '',
    country: 'India',
    pincode: '',
    phone_number: '',
  });
  const [paymentMethod, setPaymentMethod] = useState('UPI');

  useEffect(() => {
    const syncGuestCart = async () => {
      const guestCart = JSON.parse(localStorage.getItem('guest_cart'));
      if (guestCart && guestCart.length > 0) {
        try {
          for (const item of guestCart) {
            await api.post('cart/', {
              product_id: item.product_id || item.product?.id || item.id,
              size: item.size || 'Standard',
              quantity: item.quantity || 1,
            });
          }
          localStorage.removeItem('guest_cart');
        } catch (err) {
          console.error('Failed to sync guest cart:', err);
        }
      }
      await fetchCart();
    };
    syncGuestCart();
  }, [fetchCart]);

  useEffect(() => {
    const getAddresses = async () => {
      try {
        const res = await api.get('orders/address/');
        const data = Array.isArray(res.data) ? res.data : res.data.results || [];
        setSavedAddresses(data);
        if (data.length > 0) {
          setSelectedAddressId(data[0].id);
        } else {
          setIsAddingNew(true);
        }
      } catch (err) {
        console.error('Error fetching addresses in checkout:', err);
      }
    };
    getAddresses();
  }, []);

  const cartTotal = cart.reduce(
    (total, item) => total + getEffectivePrice(item) * Number(item.quantity || 1),
    0
  );
  const shippingFee = calculateShippingFee(cartTotal);
  const finalTotal = cartTotal + shippingFee;

  const handleManualInputChange = (e) => {
    const { name, value } = e.target;
    setManualAddress((prev) => ({ ...prev, [name]: value }));
  };

  const handlePlaceOrder = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const orderItems = cart.map((item) => ({
      product_id: item.product?.id || item.product_id || item.id,
      quantity: Number(item.quantity || 1),
      size: item.size || 'Standard',
    }));

    if (cartTotal <= 0) {
      setError('Error: Order total is ₹0. Please refresh your bag and try again.');
      setLoading(false);
      return;
    }

    try {
      let finalAddressId = selectedAddressId;

      if (isAddingNew || savedAddresses.length === 0) {
        const addressResponse = await api.post('orders/address/', manualAddress);
        finalAddressId = addressResponse.data.id || addressResponse.data.data?.id;
      }

      if (!finalAddressId) throw new Error('Please provide a valid delivery address.');

      const orderResponse = await api.post('orders/checkout/', {
        address_id: finalAddressId,
        items: orderItems,
        payment_method: paymentMethod,
      });
      const orderId = orderResponse.data.order.id;

      if (paymentMethod === 'COD') {
        clearCart();
        alert('Order Placed Successfully via Cash on Delivery!');
        navigate('/account');
        return;
      }

      const initResponse = await api.post('orders/payment/initiate/', { order_id: orderId });
      const selectedAddr = savedAddresses.find((a) => a.id === finalAddressId);

      const options = {
        key: import.meta.env.VITE_RAZORPAY_KEY_ID,
        amount: initResponse.data.amount,
        currency: 'INR',
        name: 'A&S Store',
        description: 'Order Payment',
        order_id: initResponse.data.razorpay_order_id,
        handler: async (response) => {
          try {
            await api.post('orders/payment/verify/', {
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            clearCart();
            alert('Payment Successful!');
            navigate('/account');
          } catch (verifyErr) {
            alert(verifyErr.response?.data?.error || 'Payment verification failed at backend.');
          }
        },
        prefill: {
          name: isAddingNew ? manualAddress.full_name : selectedAddr?.full_name || 'Customer',
          contact: isAddingNew ? manualAddress.phone_number : selectedAddr?.phone_number || '',
        },
        theme: { color: '#000000' },
      };

      const rzp1 = new window.Razorpay(options);
      rzp1.on('payment.failed', () => {
        alert('Payment failed or cancelled. Please try again.');
      });
      rzp1.open();
    } catch (err) {
      setError(err.response?.data?.error || err.message || 'Failed to process order.');
    } finally {
      setLoading(false);
    }
  };

  if (cart.length === 0) {
    return (
      <div className="pt-32 pb-20 text-center text-white min-h-screen">
        <p className="text-xs uppercase tracking-[0.2em] text-neutral-400">Your bag is empty.</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen pt-24 pb-20 text-white max-w-[1200px] mx-auto px-4 md:px-8">
      <h1 className="text-2xl font-light tracking-[0.2em] uppercase mb-12 text-center">Checkout</h1>

      {error && (
        <div className="bg-red-900/50 border border-red-500 text-red-200 text-xs p-4 mb-8 tracking-wide text-center">
          {error}
        </div>
      )}

      <div className="flex flex-col lg:flex-row gap-16">
        <div className="w-full lg:w-2/3">
          <form onSubmit={handlePlaceOrder}>
            <h2 className="text-sm tracking-widest uppercase mb-8 border-b border-white/10 pb-4">Delivery Options</h2>
            <div className="space-y-4 mb-12">
              {savedAddresses.map((addr) => (
                <label
                  key={addr.id}
                  onClick={() => {
                    setSelectedAddressId(addr.id);
                    setIsAddingNew(false);
                  }}
                  className={`block border p-6 cursor-pointer transition-colors ${
                    selectedAddressId === addr.id && !isAddingNew
                      ? 'border-white bg-white/5'
                      : 'border-neutral-800 hover:border-neutral-600'
                  }`}
                >
                  <div className="flex items-start gap-4">
                    <input
                      type="radio"
                      name="delivery_address"
                      checked={selectedAddressId === addr.id && !isAddingNew}
                      readOnly
                      className="mt-1 accent-white"
                    />
                    <div>
                      <p className="text-xs font-bold uppercase tracking-widest mb-1">{addr.full_name}</p>
                      <p className="text-xs text-gray-400">
                        {addr.address_line}, {addr.city}, {addr.state} {addr.pincode}
                      </p>
                    </div>
                  </div>
                </label>
              ))}
              <label
                onClick={() => setIsAddingNew(true)}
                className={`block border p-6 cursor-pointer transition-colors ${
                  isAddingNew ? 'border-white bg-white/5' : 'border-neutral-800 hover:border-neutral-600'
                }`}
              >
                <div className="flex items-center gap-4">
                  <input type="radio" name="delivery_address" checked={isAddingNew} readOnly className="accent-white" />
                  <span className="text-xs font-bold uppercase tracking-widest">+ Add New Address</span>
                </div>
              </label>
            </div>

            {(isAddingNew || savedAddresses.length === 0) && (
              <div className="p-6 border border-neutral-700 bg-black/50 space-y-6 mb-12">
                <div className="grid grid-cols-2 gap-6">
                  <div>
                    <label className="block text-[10px] uppercase text-gray-400 mb-2">Full Name *</label>
                    <input required type="text" name="full_name" value={manualAddress.full_name} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase text-gray-400 mb-2">Phone Number *</label>
                    <input required type="tel" name="phone_number" value={manualAddress.phone_number} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                  </div>
                </div>
                <div>
                  <label className="block text-[10px] uppercase text-gray-400 mb-2">Full Address *</label>
                  <input required type="text" name="address_line" value={manualAddress.address_line} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                </div>
                <div className="grid grid-cols-3 gap-6">
                  <div>
                    <label className="block text-[10px] uppercase text-gray-400 mb-2">City *</label>
                    <input required type="text" name="city" value={manualAddress.city} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase text-gray-400 mb-2">State *</label>
                    <input required type="text" name="state" value={manualAddress.state} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase text-gray-400 mb-2">PIN Code *</label>
                    <input required type="text" name="pincode" value={manualAddress.pincode} onChange={handleManualInputChange} className="w-full bg-transparent border-b border-white/20 pb-2 text-sm focus:outline-none focus:border-white" />
                  </div>
                </div>
              </div>
            )}

            <h2 className="text-sm tracking-widest uppercase mb-8 border-b border-white/10 pb-4">Payment</h2>
            <p className="text-[10px] text-gray-400 tracking-widest uppercase mb-6">How would you like to pay?</p>

            <div className="space-y-0 border-t border-white/10">
              {[
                { id: 'UPI', label: 'UPI', note: 'Supports instant refund' },
                { id: 'CARD', label: 'Card', badges: ['VISA', 'MC'] },
                { id: 'NETBANKING', label: 'Netbanking' },
                { id: 'COD', label: 'Cash on Delivery', note: 'Pay in cash at time of receiving' },
              ].map((method) => (
                <label
                  key={method.id}
                  onClick={() => setPaymentMethod(method.id)}
                  className="flex items-center justify-between p-6 border-b border-white/10 cursor-pointer hover:bg-white/5 transition-colors"
                >
                  <div className="flex items-center gap-4">
                    <input type="radio" name="payment_method" checked={paymentMethod === method.id} readOnly className="accent-white" />
                    <span className="font-bold text-xs tracking-widest uppercase">{method.label}</span>
                  </div>
                  {method.note && <span className="text-[10px] text-gray-500 uppercase">{method.note}</span>}
                  {method.badges && (
                    <div className="flex gap-2">
                      {method.badges.map((b) => (
                        <span key={b} className="text-[10px] bg-white text-black px-1 font-bold rounded-sm">{b}</span>
                      ))}
                    </div>
                  )}
                </label>
              ))}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-white text-black py-4 text-xs font-bold uppercase tracking-[0.2em] hover:bg-gray-200 transition-colors disabled:bg-white/50 mt-12"
            >
              {paymentMethod === 'COD' ? 'Complete Purchase' : 'Proceed to Pay'}
            </button>
          </form>
        </div>

        <div className="w-full lg:w-1/3">
          <CheckoutSummary
            cart={cart}
            subtotal={cartTotal}
            shippingFee={shippingFee}
            finalTotal={finalTotal}
          />
        </div>
      </div>
    </div>
  );
};

export default Checkout;