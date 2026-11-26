/** Text matching for keyword search. */

/** Lowercase, strip accents and punctuation, drop a leading "to", "the", "a" or "an". */
export function normalize(text: string): string {
  return text
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/^(to|the|an|a) /, '');
}
