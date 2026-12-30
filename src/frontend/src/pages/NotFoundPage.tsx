import { useEffect, useRef } from 'react';
import Box from '@mui/material/Box';
import ErrorPage from './ErrorPage';

interface NotFoundPageProps {
  hint?: string;
  /** It takes the place of what the user was working with, and the focus with it (UI-NFR-002). */
  takesFocus?: boolean;
}

export default function NotFoundPage({ hint, takesFocus = false }: NotFoundPageProps) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const heading = takesFocus ? root.current?.querySelector<HTMLElement>('h1') : null;
    heading?.setAttribute('tabindex', '-1');
    heading?.focus();
  }, [takesFocus]);

  return (
    <Box data-testid="not-found-page" ref={root}>
      <ErrorPage statusCode={404} landmark={false} hint={hint} />
    </Box>
  );
}
