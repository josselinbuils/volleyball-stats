/** The review server asked to `open` or `pull` the match `name`: its refusal thrown, a code ("busy": a run goes on another
 * match, "network" without an answer) or its own words. */
async function asked(what: 'open' | 'pull', name: string): Promise<void> {
  const response = await fetch(`/${what}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) }).catch(() => {
    throw new Error('network');
  });
  if (!response.ok) {
    const said = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(said?.error ?? `${what}: ${response.status}`);
  }
}

/** Asks the review server to open the match `name`, then goes to its review once it is open. */
export async function openMatch(name: string): Promise<void> {
  await asked('open', name);
  await reachedMatch(name);
}

/** Brings the match `name` from the server, then shows the list again. */
export async function pullMatch(name: string): Promise<void> {
  await asked('pull', name);
  location.reload();
}

/** Reloads the page once the server, started again or reading the match again, answers again. */
export async function restarted(): Promise<void> {
  // The server stops a moment after its answer.
  await new Promise((resolve) => setTimeout(resolve, 1500));
  const giveUp = Date.now() + 5 * 60_000;
  while (Date.now() < giveUp) {
    try {
      if ((await fetch('/current')).ok) {
        location.reload();
        return;
      }
    } catch {
      // Not listening yet.
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error('restart: timed out');
}

/** Goes to the review of the match `name`, keeping the tab, once the server has opened it; throws why if it could not. */
export async function reachedMatch(name: string): Promise<void> {
  const giveUp = Date.now() + 5 * 60_000;
  let why: string | undefined;
  while (Date.now() < giveUp) {
    try {
      const current = (await (await fetch('/current')).json()) as { name?: string | null; failed?: string; error?: string };
      if (current.failed === name) {
        why = current.error;
        break;
      }
      if (current.name === name) {
        // On /review, setting the same address with a hash would only scroll to it.
        if (location.pathname === '/review') {
          location.reload();
        } else {
          location.href = `/review${location.hash}`;
        }
        return;
      }
    } catch {
      // Not listening yet: the server is starting again.
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(why ?? 'open: failed');
}
