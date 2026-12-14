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