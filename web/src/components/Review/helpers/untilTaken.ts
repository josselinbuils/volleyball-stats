const RETRY_MS = 1000;

/** What `send` gives once the app takes it: no answer (it restarts: told once, `onDown`), it is sent again every RETRY_MS, and as
 * the page goes. A refusal is thrown. */
export async function untilTaken<T>(send: () => Promise<T>, onDown: (thrown: unknown) => void): Promise<T> {
  for (let told = false; ; told = true) {
    try {
      return await send();
    } catch (thrown) {
      if ((thrown as { refused?: string } | null)?.refused !== 'network') {
        throw thrown;
      }
      if (!told) {
        onDown(thrown);
      }
    }
    await new Promise<void>((resolve) => {
      const again = () => {
        clearTimeout(timer);
        window.removeEventListener('pagehide', again);
        resolve();
      };
      const timer = setTimeout(again, RETRY_MS);
      window.addEventListener('pagehide', again);
    });
  }
}
