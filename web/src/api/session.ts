// A store session can change from the storefront, the shop or the dashboard.
// Discard the previous account's recovery pointer at the shared HTTP boundary.
export const pendingOrderKey = "grade-pending-order";

export function updateStoreSession(path: string, method: string | undefined, response: Response) {
  if (
    path !== "/api/session" ||
    (method !== "POST" && method !== "DELETE") ||
    !response.ok ||
    typeof window === "undefined"
  )
    return;
  try {
    window.localStorage.removeItem(pendingOrderKey);
  } catch {
    // Storage is optional. Order history still checks the authenticated account.
  }
}
