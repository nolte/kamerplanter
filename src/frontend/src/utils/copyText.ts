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
  // Inside an open dialog, because that one takes the focus back from everything outside.
  const place = before?.closest('[role="dialog"], [role="alertdialog"]') ?? document.body;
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
  try {
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    field.remove();
    if (before instanceof HTMLElement) before.focus();
  }
}
