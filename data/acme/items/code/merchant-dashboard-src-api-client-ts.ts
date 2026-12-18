// merchant-dashboard/src/api/client.ts. Maintainer: Lucia Ferreira.
export function client(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/client`);
}
