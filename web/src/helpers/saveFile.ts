/** Whether this device hands `file` to its share sheet: a phone's. */
function shares(file: File): boolean {
  return matchMedia('(pointer: coarse)').matches && !!navigator.canShare?.({ files: [file] });
}

function download(href: string, name: string) {
  const link = document.createElement('a');
  link.href = href;
  link.download = name;
  link.click();
}

/** Hands `file` to the phone's share sheet, else saves it; saved too when the sheet is refused (asked too long after the tap). */
export async function saveFile(file: File): Promise<void> {
  if (shares(file)) {
    try {
      await navigator.share({ files: [file] });
      return;
    } catch (error) {
      // The sheet closed without a choice: nothing to save.
      if ((error as Error).name !== 'NotAllowedError') {
        return;
      }
    }
  }
  const href = URL.createObjectURL(file);
  download(href, file.name);
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

/** Saves the file at `src`, of the MIME `type`, as `name`: fetched for a phone's share sheet, else downloaded as it comes. */
export async function saveLink(src: string, name: string, type: string): Promise<void> {
  if (!shares(new File([], name, { type }))) {
    download(src, name);
    return;
  }
  const response = await fetch(src);
  if (!response.ok) {
    throw new Error(`${src}: ${response.status}`);
  }
  await saveFile(new File([await response.blob()], name, { type }));
}

/** A person's name as a file name. */
export function fileName(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-');
}
