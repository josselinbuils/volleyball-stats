import { afterEach, describe, expect, it, vi } from 'vitest';
import { dropSticky, sticky } from '@/lib/sticky';

class Shown {
  static permission = 'granted';
  static made: Shown[] = [];
  onclick: (() => void) | null = null;
  onclose: (() => void) | null = null;
  close = vi.fn(() => this.onclose?.());
  options: NotificationOptions;
  constructor(_title: string, options: NotificationOptions) {
    this.options = options;
    Shown.made.push(this);
  }
}

describe('sticky', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    Shown.made = [];
  });

  it('keeps the notification on screen until closed, or until the server stops', () => {
    vi.stubGlobal('window', { focus: vi.fn(), Notification: Shown });
    vi.stubGlobal('Notification', Shown);
    sticky('Vous pouvez retirer « SD_Card (E:) ».', { tag: 'card-m' });
    sticky('Vous pouvez retirer « USB (F:) ».', { tag: 'card-n' });
    expect(Shown.made.map((n) => n.options.requireInteraction)).toEqual([true, true]);
    Shown.made[1].onclose?.();
    dropSticky();
    expect(Shown.made[0].close).toHaveBeenCalledOnce();
    expect(Shown.made[1].close).not.toHaveBeenCalled();
  });

  it('shows nothing without the permission', () => {
    vi.stubGlobal('window', { Notification: Shown });
    vi.stubGlobal('Notification', Object.assign(Shown, { permission: 'default' }));
    sticky('Vous pouvez retirer « SD_Card (E:) ».', {});
    expect(Shown.made).toEqual([]);
    Shown.permission = 'granted';
  });
});
