// merchant-dashboard/src/pages/payouts.tsx. Maintainer: Mateo Rossi.
export function payouts(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/payouts`);
}
