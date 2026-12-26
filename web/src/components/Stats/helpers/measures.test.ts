import { describe, expect, it } from 'vitest';
import type { Contact } from '@/lib/match';
import { measures } from '@/components/Stats/helpers/measures';

describe('measures', () => {
  const touches = (type: 'serve' | 'attack', given: Partial<Contact>[]) => given.map((c, i) => ({ i, type, ...c }) as Contact);
  const of = (serves: Partial<Contact>[], attacks: Partial<Contact>[], kills = 0) => {
    const hit = touches('attack', attacks);
    return measures({ serves: touches('serve', serves), attacks: hit, kills: hit.slice(0, kills) });
  };
  const each = <K extends keyof Contact>(key: K, ...values: Contact[K][]) => values.map((v) => ({ [key]: v }));

  it('finds the fastest serve and the usual speed, leaving out the serves not measured', () => {
    const found = of(each('speed', 40, undefined, 62, 50), []);
    expect(found.fastest?.speed).toBe(62);
    expect(found.serveSpeed.value).toBe(50);
    expect(found.serveSpeed.on.map((c) => c.i)).toEqual([0, 2, 3]);
  });

  it('finds the fastest attack, and its usual speed from 5 attacks measured', () => {
    const few = of([], each('attackSpeed', 40, undefined, 62, 50));
    expect([few.attackSpeed.value, few.fastestAttack?.attackSpeed]).toEqual([null, 62]);
    expect(of([], each('attackSpeed', 40, 30, 62, 50, 45)).attackSpeed.value).toBe(45);
  });

  it('tells no usual speed from under 3 serves, but still the fastest', () => {
    const found = of(each('speed', 40, 50), []);
    expect([found.serveSpeed.value, found.fastest?.speed]).toEqual([null, 50]);
  });

  it('has nothing without a measure', () => {
    const found = of([{}], [{}]);
    expect(found).toMatchObject({ fastest: null, fastestAttack: null, winRate: { value: null }, serveSpeed: { value: null }, reach: { value: null }, timing: { value: null } });
  });

  it('tells an attack height from 5 attacks only, to the decimetre, a wild one not moving it', () => {
    expect(of([], each('reach', 2.7, 2.7, 2.7, 2.7)).reach.value).toBeNull();
    expect(of([], each('reach', 2.68, 2.72, 2.74, 2.7, 3.8)).reach.value).toBe(2.7);
  });

  it('tells a jump and its timing from 5 measured jumps only', () => {
    expect(of([], each('jump', 0.4, 0.4, 0.4, 0.4, undefined)).jump.value).toBeNull();
    const found = of([], each('jump', 0.38, 0.41, 0.4, 0.39, 0.9)).jump;
    expect([found.value, found.on.length]).toEqual([40, 5]);
    expect(of([], each('late', -40, -20, 0, -30, 60)).timing.value).toBe(-20);
  });

  it('tells the share of attacks won from 5 attacks, playing those won', () => {
    expect(of([], [{}, {}, {}, {}], 2).winRate.value).toBeNull();
    const found = of([], [{}, {}, {}, {}, {}, {}], 2).winRate;
    expect([found.value, found.on.map((c) => c.i)]).toEqual([33, [0, 1]]);
    expect(of([], [{}, {}, {}, {}, {}]).winRate.value).toBe(0);
  });
});
