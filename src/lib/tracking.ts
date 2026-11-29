import { randomInt } from "node:crypto";

// Crockford-style alphabet without ambiguous characters (0/O, 1/I/L, U).
const ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ";

/**
 * Non-guessable tracking reference, e.g. CC-7KQ2-M9XD.
 * 30^8 ≈ 6.5e11 combinations, generated with a CSPRNG.
 */
export function generateTrackingCode(): string {
  let s = "";
  for (let i = 0; i < 8; i++) s += ALPHABET[randomInt(ALPHABET.length)];
  return `CC-${s.slice(0, 4)}-${s.slice(4)}`;
}

export function normalizeTrackingCode(input: string): string {
  return input.trim().toUpperCase().replace(/\s+/g, "");
}
