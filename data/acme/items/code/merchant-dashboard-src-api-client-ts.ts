// merchant-dashboard/src/api/client.ts. Maintainer: Oscar Lindgren.
export function client(merchantId: string) {
  return fetch(`/api/merchants/${merchantId}/client`);
}
