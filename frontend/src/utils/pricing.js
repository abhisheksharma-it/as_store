export const FREE_SHIPPING_THRESHOLD = 4999;
export const STANDARD_SHIPPING_FEE = 199;

export const getEffectivePrice = (item) => {
  const prod = item?.product;
  const rawDiscount = prod?.discount_price ?? item?.discount_price;
  const rawPrice = prod?.price ?? item?.price;

  const discount = Number(rawDiscount);
  if (Number.isFinite(discount) && discount > 0) {
    return discount;
  }

  const price = Number(rawPrice);
  return Number.isFinite(price) && price > 0 ? price : 0;
};

export const calculateShippingFee = (subtotal) => {
  const amount = Number(subtotal) || 0;
  if (amount <= 0) return 0;
  return amount >= FREE_SHIPPING_THRESHOLD ? 0 : STANDARD_SHIPPING_FEE;
};