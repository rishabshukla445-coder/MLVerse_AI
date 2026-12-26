const KEY = "mlverse.client.v1";
let cached: string | null = null;

/** A random ID for this browser. It keeps a guest's datasets and experiments private. */
export function getClientId(): string {
  if (typeof window === "undefined") return "";
  if (cached) return cached;
  let id = window.localStorage.getItem(KEY);
  if (!id || !/^[A-Za-z0-9-]{16,64}$/.test(id)) {
    id = crypto.randomUUID();
    window.localStorage.setItem(KEY, id);
  }
  cached = id;
  return id;
}