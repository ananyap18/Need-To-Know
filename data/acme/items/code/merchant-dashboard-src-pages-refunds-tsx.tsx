// merchant-dashboard/src/pages/refunds.tsx. Maintainer: Lucia Ferreira.
export function refunds(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/refunds`);
}
