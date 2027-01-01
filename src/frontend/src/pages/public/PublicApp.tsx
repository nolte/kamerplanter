import { useTranslation } from 'react-i18next';
import { RouterProvider } from 'react-router-dom';
import ErrorBoundary from '@/components/common/ErrorBoundary';
import { ThemeContextProvider } from '@/theme';
import { publicRouter } from './publicRouter';

export default function PublicApp() {
  const { t } = useTranslation();
  return (
    <ErrorBoundary
      variant="page"
      title={t('common.appError.title')}
      hint={t('common.appError.hint')}
      reloadLabel={t('common.appError.reloadPage')}
      testId="app-error"
      boundaryName="public-page"
    >
      <ThemeContextProvider>
        <RouterProvider router={publicRouter} />
      </ThemeContextProvider>
    </ErrorBoundary>
  );
}
