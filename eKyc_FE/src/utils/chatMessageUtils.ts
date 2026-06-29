/**
 * Helpers for chat message ids and timestamps.
 * Impure (time-based) logic lives here so component code stays pure for React.
 */

export function createMessageId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).substring(2, 15)}`;
}

export function createTimestamp(): Date {
  return new Date();
}

/** Single "now" for multiple messages (e.g. user + cancel in one action). */
export function getNow(): { now: number; date: Date } {
  const now = Date.now();
  return { now, date: new Date(now) };
}
