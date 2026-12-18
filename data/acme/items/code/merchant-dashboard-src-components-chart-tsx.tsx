// merchant-dashboard/src/components/Chart.tsx. Maintainer: Victor Alvarez.
export function chart(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/chart`);
}
