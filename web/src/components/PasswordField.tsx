import { useId, useState } from 'react';
import { Dices, Eye, EyeOff } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Tip } from '@/components/Tip';
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from '@/components/ui/input-group';
import { cn } from '@/lib/utils';
import { newPassword } from '@/lib/videoPassword';

/** A password typed hidden, shown on request, `min` characters at least (said once some are typed); with `generate`, a
 * button making a new one, shown. */
export function PasswordField({
  label,
  value,
  onChange,
  min,
  generate = false,
  autoFocus = false,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  min: number;
  generate?: boolean;
  autoFocus?: boolean;
  placeholder?: string;
}) {
  const { t } = useTranslation();
  const id = useId();
  const [shown, setShown] = useState(false);
  const short = value !== '' && value.trim().length < min;

  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <div className="flex gap-2">
        <InputGroup className="flex-1">
          <InputGroupInput
            id={id}
            type={shown ? 'text' : 'password'}
            autoComplete="new-password"
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
            autoFocus={autoFocus}
            value={value}
            placeholder={placeholder}
            aria-invalid={short || undefined}
            aria-describedby={short ? `${id}-short` : undefined}
            onChange={(e) => onChange(e.target.value)}
            className={cn(shown && 'font-mono')}
          />
          <InputGroupAddon align="inline-end">
            <Tip label={t(shown ? 'passwords.hide' : 'passwords.show')}>
              <InputGroupButton size="icon-xs" aria-label={t(shown ? 'passwords.hide' : 'passwords.show')} onClick={() => setShown((s) => !s)}>
                {shown ? <EyeOff aria-hidden /> : <Eye aria-hidden />}
              </InputGroupButton>
            </Tip>
          </InputGroupAddon>
        </InputGroup>
        {generate && (
          <Tip label={t('passwords.generate')}>
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="bg-card"
              aria-label={t('passwords.generate')}
              onClick={() => {
                onChange(newPassword());
                setShown(true);
              }}
            >
              <Dices aria-hidden />
            </Button>
          </Tip>
        )}
      </div>
      {short && (
        <p id={`${id}-short`} className="m-0 text-xs text-muted-foreground">
          {t('passwords.min', { count: min })}
        </p>
      )}
    </div>
  );
}
