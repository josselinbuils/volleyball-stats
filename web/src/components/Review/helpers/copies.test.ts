import { describe, expect, it } from 'vitest';
import { copyFacts } from '@/components/Review/helpers/copies';

describe('copyFacts', () => {
  it('says what differs and points at the copy that alone holds more', () => {
    const found = copyFacts({ mine: { checked: 79, changes: 0, names: [] }, theirs: { checked: 120, changes: 57, names: ['Paul'] } });

    expect(found.mine).toEqual({ checked: 79, changes: 0, names: [] });
    expect(found.theirs).toEqual({ checked: 120, changes: 57, names: ['Paul'] });
    expect(found.best).toBe('take');
  });

  it('points at no copy when both hold something the other lacks, and says nothing of what is the same', () => {
    const found = copyFacts({ mine: { checked: 80, changes: 3, names: [] }, theirs: { checked: 80, changes: 0, names: ['Paul'] } });

    expect(found.mine).toEqual({ checked: null, changes: 3, names: [] });
    expect(found.theirs).toEqual({ checked: null, changes: 0, names: ['Paul'] });
    expect(found.best).toBeNull();
  });

  it('says nothing of copies that could not be compared, nor of two alike', () => {
    const none = { checked: null, changes: null, names: [] };

    expect(copyFacts(undefined)).toEqual({ mine: none, theirs: none, best: null });
    expect(copyFacts({ mine: { checked: 5, changes: 0, names: [] }, theirs: { checked: 5, changes: 0, names: [] } })).toEqual({ mine: none, theirs: none, best: null });
  });
});
