// merchant-dashboard/src/pages/payouts.tsx. Maintainer: Victor Alvarez.
export function payouts(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/payouts`);
}
