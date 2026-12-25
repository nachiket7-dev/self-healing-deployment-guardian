/** The largest seed the API accepts (MAX_SEED in backend/app/schemas.py). */
export const MAX_SEED = 2 ** 31 - 1;

/** The seed a person typed, or null while it is empty or not one the API would accept. */
export function parseSeed(text: string): number | null {
  return /^\d+$/.test(text) && Number(text) <= MAX_SEED ? Number(text) : null;
}
