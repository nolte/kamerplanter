/**
 * Puts `text` on the clipboard. `false`: the browser did not let us, and the person has to copy it by hand.
 *
 * `navigator.clipboard` exists only on https and localhost, and may refuse after a request took too long. A garden on
 * plain http in the home network is an ordinary installation, so the old way stays as the second try.
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return copyBySelection(text);
  }
}

function copyBySelection(text: string): boolean {
  const before = document.activeElement;
  // Inside an open dialog, because that one takes the focus back from everything outside. The focus alone does not
  // tell: a button that was disabled while its dialog saved has lost it to the page.
  const dialogs = document.querySelectorAll('[role="dialog"], [role="alertdialog"]');
  const place =
    before?.closest('[role="dialog"], [role="alertdialog"]') ??
    dialogs[dialogs.length - 1] ??
    document.body;
  const field = document.createElement('textarea');
  field.value = text;
  field.readOnly = true;
  field.setAttribute('aria-hidden', 'true');
  field.style.position = 'fixed';
  field.style.opacity = '0';
  place.append(field);
  // `select()` alone neither moves the focus everywhere nor selects anything on iOS.
  field.focus({ preventScroll: true });
  field.setSelectionRange(0, text.length);
  // The browser says "copied" also for an empty selection: hand over the text itself, and only that counts.
  let handedOver = false;
  const onCopy = (event: ClipboardEvent) => {
    if (!event.clipboardData) return;
    event.clipboardData.setData('text/plain', text);
    event.preventDefault();
    event.stopImmediatePropagation();
    handedOver = true;
  };
  document.addEventListener('copy', onCopy, { capture: true });
  try {
    return document.execCommand('copy') && handedOver;
  } catch {
    return false;
  } finally {
    document.removeEventListener('copy', onCopy, { capture: true });
    field.remove();
    if (before instanceof HTMLElement) before.focus();
  }
}
