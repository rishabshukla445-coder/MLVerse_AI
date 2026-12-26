// Verified CAPTCHA status lives in module memory only. Never persisted to
// localStorage or sessionStorage, so a reload requires a new challenge.
let verified: { token: string; expiresAt: number } | null = null;

export function setVerified(token: string, expiresInSeconds: number): void {
  verified = { token, expiresAt: Date.now() + expiresInSeconds * 1000 };
}

export function getVerified(): string | null {
  if (!verified) return null;
  if (Date.now() >= verified.expiresAt) {
    verified = null;
    return null;
  }
  return verified.token;
}

export function clearVerified(): void {
  verified = null;
}
