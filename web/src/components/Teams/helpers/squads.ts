import type { Suggestion } from '@/lib/review';

/** A picture of a player: one of a match's, else a file chosen for them (no `match`). */
export interface SquadPicture {
  file: string;
  match?: string;
}

/** A player of a team, as roster.py tells it. */
export interface SquadPlayer {
  name: string;
  jersey: number | null;
  /** The one chosen, else the last match's. */
  picture: SquadPicture | null;
  chosen: boolean;
  /** The matches' pictures, the last one first. */
  choices: SquadPicture[];
  /** The club's other teams they play in. */
  also: string[];
  /** Their own team among these, the only one listing them: null while not known, each then listing them. */
  home: string | null;
  /** The club's other teams with someone else of their name. */
  namesakes: string[];
  /** Whether they agreed to appear unblurred in the clips shared on social networks, and since when (local time). */
  social: boolean;
  since: string | null;
  /** Their accounts there, without the @. */
  handles: Handles;
}

export type Handles = { instagram?: string; tiktok?: string };
export const NETWORKS = ['instagram', 'tiktok'] as const;

export interface Squad {
  name: string;
  /** One of the club's teams, those of its dialog, or another seen in a match. */
  club: boolean;
  matches: number;
  players: SquadPlayer[];
}

/** What the server tells after an edit: the teams, the names the open review's cards now list, whether it shows a name changed. */
export interface Edited {
  teams: Squad[];
  roster: [Suggestion[], Suggestion[]] | null;
  here: boolean;
}

/** The address of a player's picture, a new one being its data: URL. */
export function pictureUrl(picture: SquadPicture | string): string {
  if (typeof picture === 'string') {
    return picture;
  }
  return `/app/teams/picture?${new URLSearchParams(picture.match ? { file: picture.file, match: picture.match } : { file: picture.file }).toString()}`;
}

/** The teams to show: the club's, and the one asked (`first`), there even without a player named yet. */
export function shownTeams(squads: Squad[], first: string | undefined): Squad[] {
  const shown = squads.filter((s) => s.club || s.name === first);
  return !first || shown.some((s) => s.name === first) ? shown : [...shown, { name: first, club: false, matches: 1, players: [] }];
}

/** The club's teams a player of `squad` may also play in. */
export function otherTeams(squads: Squad[], squad: Squad): string[] {
  return squad.club ? squads.filter((s) => s.club && s.name !== squad.name).map((s) => s.name) : [];
}
