import { createBrowserRouter } from 'react-router-dom';
import PublicPlantPage from './PublicPlantPage';

/** A data router, because the guard for unsaved input needs one. Its address is not one of the app's routes. */
export const publicRouter = createBrowserRouter([
  { path: '/p/:address', element: <PublicPlantPage /> },
  { path: '*', element: <PublicPlantPage /> },
]);
