import { useTranslation } from 'react-i18next';
import { folderTeams } from '@/components/helpers/listed';
import { useFormat } from '@/lib/format';

/** How a match's folder is said: its teams (`known`: as the list writes them), then its day. */
export function useFolderLabel(known?: string[]) {
  const { t } = useTranslation();
  const f = useFormat();
  return (folder: string) => {
    const [one, two] = folderTeams(folder, known);
    const day = folder.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
    return [two ? t('matchTitle', { one, two }) : one, day && f.day(day)].filter(Boolean).join(' · ');
  };
}
