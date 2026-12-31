import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { StoreProvider } from './state/store';
import { isUuid } from './uuid';
import './index.css';

const configuredWorkerId = import.meta.env.VITE_DEMO_WORKER_ID?.trim();
const workerId = isUuid(configuredWorkerId) ? configuredWorkerId : undefined;

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <StoreProvider>
      <App workerId={workerId} />
    </StoreProvider>
  </StrictMode>,
);
