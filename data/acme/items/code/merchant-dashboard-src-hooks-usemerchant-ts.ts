// merchant-dashboard/src/hooks/useMerchant.ts. Maintainer: Chen Wei.
export function useMerchant(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/usemerchant`);
}
