import { UserRound } from 'lucide-react';
import { pictureUrl, type SquadPicture } from '@/components/Teams/helpers/squads';

/** A player's picture, a figure without one. */
export function Face({ picture, alt = '' }: { picture: SquadPicture | string | null; alt?: string }) {
  return picture ? (
    <img src={pictureUrl(picture)} alt={alt} loading="lazy" className="aspect-[3/4] w-full bg-muted object-cover object-top" />
  ) : (
    <span className="grid aspect-[3/4] w-full place-items-center bg-muted text-muted-foreground">
      <UserRound aria-hidden className="size-1/3" strokeWidth={1.25} />
    </span>
  );
}
