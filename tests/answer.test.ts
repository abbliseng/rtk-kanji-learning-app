import { describe, expect, it } from 'vitest';
import { normalize } from '../src/lib/answer';

describe('normalize', () => {
  it('folds case, accents, punctuation and leading articles', () => {
    expect(normalize('  The Sign-of the Snake! ')).toBe('sign of the snake');
    expect(normalize('Saké')).toBe('sake');
    expect(normalize('to beckon')).toBe('beckon');
  });
});
