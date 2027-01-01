import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { initPublicI18n } from '@/i18n';
import PublicApp from '@/pages/public/PublicApp';

/**
 * Entry of `public.html`: the pages for people without an account (F-42), a bundle of their own.
 *
 * Nothing of the signed-in app runs here: no sign-in, no stored data, no service worker. No consent banner, because
 * nothing asks for a consent, and so no error tracking: its events would carry the secret part of the address.
 */
function mount() {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <PublicApp />
    </StrictMode>,
  );
}

void initPublicI18n()
  // The German core is there in any case; a page with some keys is better than none.
  .catch((err: unknown) => console.warn('[i18n] public texts failed to load', err))
  .then(mount);
