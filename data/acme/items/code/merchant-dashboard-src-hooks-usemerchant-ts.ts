// merchant-dashboard/src/hooks/useMerchant.ts. Maintainer: Jade Morgan.
export function useMerchant(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/usemerchant`);
}
