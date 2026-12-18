// merchant-dashboard/src/pages/refunds.tsx. Maintainer: Bob Tanaka.
export function refunds(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/refunds`);
}
