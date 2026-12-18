import React from 'react';
import { formatImageUrl } from '../../utils/formatImageUrl';
import { FREE_SHIPPING_THRESHOLD, getEffectivePrice } from '../../utils/pricing';

export default function CheckoutSummary({ cart, subtotal, shippingFee, finalTotal }) {
  const remainingForFree = Math.max(0, FREE_SHIPPING_THRESHOLD - subtotal);

  return (
    <div className="bg-[#0a0a0a] p-8 border border-white/10 sticky top-32">
      <h2 className="text-xs font-bold tracking-[0.2em] uppercase mb-6">Order Summary</h2>

      <div className="space-y-4 mb-6 max-h-[300px] overflow-y-auto pr-2">
        {cart.map((item, index) => {
          const prod = item.product || item;
          const qty = Number(item.quantity || 1);
          const lineTotal = getEffectivePrice(item) * qty;
          const imgSrc = formatImageUrl(prod) || item.image;

          return (
            <div key={item.id || `${prod.id}-${item.size}-${index}`} className="flex justify-between items-center text-sm font-light gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <img src={imgSrc} alt={prod.title} className="w-10 h-14 object-cover shrink-0 bg-[#111]" />
                <div className="min-w-0">
                  <p className="text-neutral-200 text-xs uppercase tracking-wider truncate">{prod.title}</p>
                  <p className="text-[10px] text-neutral-500 uppercase tracking-widest mt-1">
                    Size: {item.size || 'Standard'} · Qty: {qty}
                  </p>
                </div>
              </div>
              <span className="text-xs tracking-wider shrink-0">₹{lineTotal.toLocaleString('en-IN')}</span>
            </div>
          );
        })}
      </div>

      <div className="border-t border-white/10 pt-6 space-y-3">
        <div className="flex justify-between text-xs text-neutral-400 uppercase tracking-widest">
          <span>Order Value</span>
          <span>₹{subtotal.toFixed(2)}</span>
        </div>
        <div className="flex justify-between text-xs text-neutral-400 uppercase tracking-widest">
          <span>Delivery Fee</span>
          {shippingFee === 0 ? (
            <span className="text-emerald-400 font-medium">FREE</span>
          ) : (
            <span className="text-white">₹{shippingFee.toFixed(2)}</span>
          )}
        </div>
        {remainingForFree > 0 && (
          <p className="text-[10px] tracking-[0.15em] uppercase text-neutral-500 pt-1">
            Add ₹{remainingForFree.toLocaleString('en-IN')} more for complimentary shipping
          </p>
        )}
      </div>

      <div className="border-t border-white/10 mt-6 pt-6 flex justify-between items-center font-bold">
        <span className="text-xs tracking-[0.2em] uppercase">Total</span>
        <span className="text-base tracking-wider">₹{finalTotal.toFixed(2)}</span>
      </div>
    </div>
  );
}