import { noBall } from '@/helpers/contacts';
import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';
import { Check, Maximize, Minimize } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tip } from '@/components/Tip';
import { VideoButton } from '@/components/VideoButton';
import { Card, CardContent } from '@/components/ui/card';
import { cn } from '@/lib/utils';
import { useFullscreen } from '@/hooks/useFullscreen';
import { match, rallies } from '@/lib/match';
import type { Edit, Named, Question, ReportChanges, Timeout, TimeoutChange, Was } from '@/lib/review';
import type { NameOf } from '@/components/Review/helpers/players';
import { keptPlace, liveReports, openingTime, pageSpans, REPORT_LEAD_S, type Span } from '@/components/Review/helpers/report';
import type { View } from '@/components/Review/helpers/timeline';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { MatchTimeline } from '@/components/Review/MatchTimeline';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import { RESULTS, ReportEditor, TYPES, type Caption } from '@/components/Review/ReportEditor';
import { KeyHint, withKey } from '@/components/Review/KeyHint';
import { useShortcuts } from '@/components/Review/helpers/shortcuts';
import { NONE_HELD, type Held } from '@/components/Review/helpers/kept';
import { Shortcuts } from '@/components/Review/Shortcuts';
import { slowStarts } from '@/components/Review/helpers/scrub';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';

// Where the Match tab's video stood when last left: the tab opens there again, not at the first rally to check.
const placeKey = () => `review.at.${match.video}`;
function placeKept(checked: number): number | null {
  try {
    const reloaded = (performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined)?.type === 'reload';
    return keptPlace(localStorage.getItem(placeKey()), checked, reloaded);
  } catch {
    return null;
  }
}

// The video is where it was sent within this, in seconds; a seek may take this long.
const SEEK_S = 0.15;
const SEEK_WAIT_MS = 1500;

/** Focuses a list and opens it, where the browser can (else focused, the keys open it). */
const openList = (select: HTMLSelectElement | null) => {
  select?.focus();
  try {
    select?.showPicker();
  } catch {
    // Focused only.
  }
};

/** The whole match to correct: its video, the bar of its rallies, touches and the viewers' reports
 * under it, the touches around where it stands beside it, each rally's reports left to handle under
 * its header. */
export function MatchTab({
  width,
  height,
  players,
  nameOf,
  saved,
  checked,
  comments,
  onComment,
  picks,
  unsure,
  said,
  onPick,
  timeouts,
  onTimeout,
  reports,
  restorable,
  onSend,
  flush,
  onHandled,
  timeRef: clipTime,
  onUnsaved,
  running,
  frozen,
  failed,
}: {
  width: number;
  height: number;
  players: Named[];
  nameOf: NameOf;
  /** The corrections saved and not applied yet. */
  saved: Partial<ReportChanges>;
  /** The rallies checked, by their key. */
  checked: number[];
  /** The owner's notes on the rallies, by their key. */
  comments: Record<number, string>;
  onComment: (rally: number, text: string) => Promise<boolean>;
  /** The touches in the films, by their frame. */
  picks: Set<number>;
  /** The touches whose player the pipeline is unsure of, by their frame. */
  unsure: number[];
  /** The touches whose player was answered, by their frame. */
  said: number[];
  onPick: (frame: number, picked: boolean) => void;
  timeouts: Timeout[];
  onTimeout: (change: TimeoutChange) => Promise<unknown>;
  /** The report questions left: each a rally's reports. */
  reports: Question[];
  /** The rallies an edit unchecked, by their key: as they were when last checked. */
  restorable: Record<string, Was>;
  /** Saves the corrections, rallies checked or unchecked with them: whether it went. */
  onSend: (body: Edit) => Promise<boolean>;
  /** Set by the editor to what saves its corrections waiting at once. */
  flush: RefObject<(() => Promise<boolean>) | null>;
  onHandled: (report: Question, changes: ReportChanges, wrong?: boolean) => Promise<unknown>;
  /** Where the video stands, to the frame. */
  timeRef: RefObject<number>;
  /** How many rallies have corrections not saved yet. */
  onUnsaved: (count: number) => void;
  /** A run goes (an apply): the corrections wait until it ends. */
  running: boolean;
  /** The match is analysed again: nothing here is corrected meanwhile. */
  frozen: boolean;
  /** A save that failed, shown here in full screen, which hides the page's own. */
  failed: ReactNode;
}) {
  const { t } = useTranslation();
  const { shownKey } = useShortcuts();
  const [now, setNow] = useState(0);
  const [seek, setSeek] = useState<{ time: number; n: number; play?: boolean }>();
  const [caption, setCaption] = useState<Caption | null>(null);
  const [rallyLabel, setRallyLabel] = useState<string | null>(null);
  // The rallies as they stand with the corrections, on both bars.
  const [spans, setSpans] = useState<Span[]>(() => pageSpans(rallies, match.fps));
  const playing = useRef(false);
  const [clip] = useState(() => {
    const at = placeKept(checked.length) ?? openingTime(rallies, checked, reports, match.fps);
    // Left before the video says where it stands, the place kept is this one.
    clipTime.current = at;
    return { start: at, end: at, around: 0, boxes: [] };
  });
  const checkedNow = useRef(checked.length);
  checkedNow.current = checked.length;
  // Kept when the page or the tab goes: a reload from another tab still finds this one's last place.
  useEffect(() => {
    const keep = () => {
      try {
        localStorage.setItem(placeKey(), JSON.stringify({ at: clipTime.current, checked: checkedNow.current }));
      } catch {
        // No storage: the tab opens at the first rally to check.
      }
    };
    window.addEventListener('pagehide', keep);
    return () => {
      window.removeEventListener('pagehide', keep);
      keep();
    };
  }, []);
  // Where the video goes (`from`) and what it goes there for (`to`, after a lead-in): the list shows `to` meanwhile.
  const [lead, setLead] = useState<{ from: number; to: number } | null>({ from: clip.start, to: clip.start + REPORT_LEAD_S });
  const leading = useRef({ since: performance.now(), in: false });
  useEffect(() => {
    if (!lead) {
      return;
    }
    const inLead = now >= lead.from - SEEK_S && now < Math.max(lead.to, lead.from + SEEK_S);
    leading.current.in ||= inLead;
    // Passed, or left for elsewhere; the seek may still be under way before that.
    if (leading.current.in ? !inLead || now >= lead.to : performance.now() - leading.current.since > SEEK_WAIT_MS) {
      setLead(null);
    }
  }, [now, lead]);
  const listPlace = useRef({ top: 0, scrolled: 0 });
  // Straight to the bar: the list scrolling renders nothing else.
  const showView = useRef<((view: View | null) => void) | null>(null);
  const go = (time: number, play?: boolean, to = time) => {
    const from = Math.max(0, time);
    leading.current = { since: performance.now(), in: false };
    setLead({ from, to: Math.max(from, to) });
    setSeek((s) => ({ time: from, n: (s?.n ?? 0) + 1, play }));
  };
  // The warnings as the editor finds them.
  const [touchTimes, setTouchTimes] = useState<number[]>([]);
  // For the video's loop, which keeps the first onTime given.
  const touchesNow = useRef(touchTimes);
  touchesNow.current = touchTimes;
  const [found, setFound] = useState<{ times: number[]; warned: number[]; joined: number[] }>({ times: [], warned: [], joined: [] });
  const live = liveReports(reports, new Set(found.joined));
  const flags = live.flatMap((q) => q.reports ?? []).map((r) => ({ ...r, auto: r.kind?.startsWith('auto.') ?? false }));
  // A viewer's report flags the touch they saw; an automatic one is about the rally.
  const seen = flags.filter((r) => !r.auto);
  // Checked, with no report open on it nor corrections not saved since.
  const open = new Set(live.map((q) => q.rally));
  const [unsaved, setUnsaved] = useState<Set<number>>(new Set());
  useEffect(() => {
    onUnsaved(unsaved.size);
  }, [unsaved]);
  useEffect(() => () => onUnsaved(0), []);
  // The rallies checked while a run went count, saved once it ends.
  const [held, setHeld] = useState<Held>(NONE_HELD);
  const green = new Set([...checked.filter((k) => !unsaved.has(k)), ...held.checked].filter((k) => !open.has(k) && !held.unchecked.includes(k)));
  const warned = new Set(found.warned);
  // The automatic reports the editor's warnings do not already show.
  const unwarned = live.filter((q) => q.rally == null || !warned.has(q.rally)).flatMap((q) => (q.reports ?? []).filter((r) => r.kind?.startsWith('auto.')));
  // The video, its bar and the editor fill the screen, the video as large as what is under it leaves room for, the timeline
  // and the rally's section as wide as it, the list right beside it.
  const block = useRef<HTMLDivElement>(null);
  const [full, toggleFull] = useFullscreen(block);

  return (
    <Card>
      <CardContent className="grid grid-cols-[minmax(0,1fr)] gap-6">
        <div
          ref={block}
          inert={frozen}
          className={cn(
            'grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:grid-rows-[auto_1fr]',
            full &&
              'fixed inset-0 z-40 h-screen overflow-y-auto overscroll-contain bg-background p-4 lg:grid-cols-[minmax(0,var(--video-w,1fr))_minmax(20rem,26rem)] lg:grid-rows-[minmax(0,1fr)_auto] lg:justify-center',
          )}
        >
          <div className={cn('grid min-w-0 gap-4', full && 'max-lg:mx-auto max-lg:w-full max-lg:max-w-[calc((100vh-11rem)*16/9)] lg:h-full lg:grid-rows-[minmax(0,1fr)_auto] lg:self-stretch')}>
            <ClipVideo
              clip={clip}
              width={width}
              height={height}
              timeRef={clipTime}
              seek={seek}
              free
              autoPlay={false}
              caption={caption}
              captionEdit={
                caption?.setPlayer &&
                ((close, part) => (
                  // The touch's action and result, as in its card, above its player.
                  <div className="grid gap-1.5 p-1.5">
                    <div className="flex gap-1.5">
                      <NativeSelect
                        className="min-w-0 flex-1"
                        aria-label={t('review.reportType')}
                        value={caption.type}
                        // The action clicked: its list opens.
                        ref={part === 0 ? openList : undefined}
                        onChange={(e) => (caption.setType?.(e.target.value), e.currentTarget.blur())}
                      >
                        {TYPES.map((type) => (
                          <NativeSelectOption key={type} value={type}>
                            {withKey(t, t(`types.${type}`), shownKey(type))}
                          </NativeSelectOption>
                        ))}
                      </NativeSelect>
                      <NativeSelect
                        className="min-w-0 flex-1"
                        aria-label={t('review.reportResult')}
                        value={caption.result}
                        disabled={noBall(caption)}
                        onChange={(e) => (caption.setResult?.(e.target.value), e.currentTarget.blur())}
                      >
                        {RESULTS.map((result) => (
                          <NativeSelectOption key={result} value={result}>
                            {t(`results.${result}`)}
                          </NativeSelectOption>
                        ))}
                      </NativeSelect>
                    </div>
                    <PlayerSelect
                      players={players}
                      nameOf={nameOf}
                      value={caption.player}
                      likely={caption.likely}
                      empty={t('review.pickPlayer')}
                      label={t('review.reportPlayer')}
                      autoFocus={part !== 0}
                      onDone={close}
                      onChange={(who) => who && caption.setPlayer?.(who)}
                    />
                  </div>
                ))
              }
              captionAction={
                caption?.validate && (
                  <Tip label={withKey(t, caption.validate.label, shownKey('validate'))}>
                    {/* As tall as the caption; on a phone its icon only, to stay on the video. */}
                    <Button
                      size="sm"
                      className="h-8 rounded-full px-3 max-sm:w-8 max-sm:px-0"
                      aria-label={caption.validate.label}
                      busy={caption.validate.busy}
                      disabled={caption.validate.disabled}
                      onClick={caption.validate.run}
                    >
                      <Check aria-hidden />
                      <span className="max-sm:sr-only">{t('review.validate')}</span>
                      <KeyHint k={shownKey('validate')} />
                    </Button>
                  </Tip>
                )
              }
              spans={spans}
              onPaused={(paused) => (playing.current = !paused)}
              marks={flags.map((r) => r.time)}
              warnings={found.times}
              touches={touchTimes}
              showTime
              onTime={(at: number) => setNow((n) => (Math.abs(n - at) >= 0.1 || slowStarts(touchesNow.current, n, at) ? at : n))}
              extra={
                <>
                  <Shortcuts tab="match" />
                  {document.fullscreenEnabled && (
                    <VideoButton label={t(full ? 'review.exitFullScreen' : 'review.fullScreen')} onClick={toggleFull}>
                      {full ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
                    </VideoButton>
                  )}
                </>
              }
            />
            <MatchTimeline
              rallies={spans}
              now={now}
              saved={saved}
              reports={seen}
              warnings={[...found.times.map((time) => ({ time })), ...unwarned]}
              green={green}
              warned={warned}
              comments={comments}
              timeouts={timeouts}
              title={rallyLabel}
              showView={showView}
              onSeek={(time) => go(time)}
            />
            {full && failed}
          </div>
          <ReportEditor
            place={listPlace}
            onWarnings={setFound}
            onUnsaved={(keys) => setUnsaved(new Set(keys))}
            running={running}
            frozen={frozen}
            onHeld={setHeld}
            onTouches={setTouchTimes}
            onRallies={setSpans}
            isPlaying={() => playing.current}
            reports={seen}
            players={players}
            nameOf={nameOf}
            now={now}
            target={lead?.to}
            timeOf={() => clipTime.current}
            onPlay={(at) => go(at - REPORT_LEAD_S, true, at)}
            onPause={(at) => go(at, false)}
            onSend={onSend}
            flush={flush}
            onOnward={(rally) => {
              const k = spans.findIndex((r) => r.key === rally);
              if (k >= 0 && spans[k + 1]) {
                go(spans[k + 1].start - REPORT_LEAD_S, true, spans[k + 1].start);
              }
            }}
            green={green}
            checked={new Set(checked)}
            restorable={restorable}
            onCaption={setCaption}
            onView={(view) => showView.current?.(view)}
            onRallyLabel={setRallyLabel}
            questions={reports}
            onHandled={onHandled}
            saved={saved}
            comments={comments}
            onComment={onComment}
            picks={picks}
            unsure={unsure}
            said={said}
            onPick={onPick}
            timeouts={timeouts}
            onTimeout={onTimeout}
          />
        </div>
      </CardContent>
    </Card>
  );
}
