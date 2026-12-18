// merchant-dashboard/src/components/Chart.tsx. Maintainer: Gabriel Souza.
export function chart(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/chart`);
}
