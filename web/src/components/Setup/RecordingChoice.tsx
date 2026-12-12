import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import type { Recording } from '@/components/Setup/helpers/setup';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { clock, useFormat } from '@/lib/format';

/** Which of a source's `recordings`: each by its start, else its rank, and its length. */
export function RecordingChoice({ recordings, value, onChange }: { recordings: Recording[]; value: number; onChange: (recording: number) => void }) {
  const { t } = useTranslation();
  const f = useFormat();
  const id = useId();
  return (
    <div className="grid gap-1.5">
      <span id={id} className="font-medium">
        {t('app.import.recording')}
      </span>
      <RadioGroup aria-labelledby={id} value={String(value)} onValueChange={(k) => onChange(Number(k))} className="gap-1.5">
        {recordings.map((r, k) => (
          <label key={k} className="flex items-center gap-2">
            <RadioGroupItem value={String(k)} />
            <span className="tabular-nums">
              {r.start ? f.when(r.start) : t('app.import.recordingN', { n: k + 1 })} · {clock(r.duration)}
            </span>
          </label>
        ))}
      </RadioGroup>
    </div>
  );
}
