import { useEffect, useState } from 'react';
import { VideoChoice } from '@/components/VideoChoice';
import { ClubBar } from '@/components/ClubBar';
import { Coach } from '@/components/Coach/Coach';
import { Quiz } from '@/components/Quiz/Quiz';
import { CourtChart } from '@/components/CourtChart/CourtChart';
import { Header } from '@/components/Header/Header';
import { MyMatch } from '@/components/MyMatch/MyMatch';
import { PlayersTable } from '@/components/Stats/PlayersTable';
import { RallyCharts } from '@/components/RallyCharts/RallyCharts';
import { Story } from '@/components/Story/Story';
import { Trophies } from '@/components/Trophies/Trophies';
import { Watch } from '@/components/Watch/Watch';
import { PlayerProvider } from '@/lib/player';
import { match } from '@/lib/match';
import { SetProvider } from '@/lib/sets';

/** Whether the address asks for the quiz (`#quiz`, the list's button), and the way back to the match. */
function useQuiz(): [boolean, () => void] {
  const [quiz, setQuiz] = useState(() => location.hash === '#quiz');
  useEffect(() => {
    const follow = () => setQuiz(location.hash === '#quiz');
    window.addEventListener('hashchange', follow);
    return () => window.removeEventListener('hashchange', follow);
  }, []);
  const leave = () => {
    history.replaceState(null, '', location.pathname + location.search);
    setQuiz(false);
  };
  return [quiz, leave];
}

export function App() {
  const [quiz, leaveQuiz] = useQuiz();
  return (
    <PlayerProvider>
      <SetProvider>
        <ClubBar club={match.club} />
        <VideoChoice />
        {quiz ? (
          <Quiz onLeave={leaveQuiz} />
        ) : (
          <main className="mx-auto grid w-full max-w-6xl gap-5 px-4 pt-8 pb-16 max-sm:pt-5 max-sm:gap-4">
            <Header />
            <Story />
            <PlayersTable />
            <Watch />
            <CourtChart />
            <MyMatch />
            <Trophies />
            <Coach />
            <RallyCharts />
          </main>
        )}
      </SetProvider>
    </PlayerProvider>
  );
}
