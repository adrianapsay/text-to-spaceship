import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
// The paper screens' two faces, bundled so the app still runs offline (DESIGN.md paper system).
import '@fontsource-variable/archivo/wght.css';
import '@fontsource/ibm-plex-mono/latin-500.css';
import '@fontsource/ibm-plex-mono/latin-600.css';
import App from './App';
import './theme.css';
import './paper.css';

// ?mock: a replayed sample conversation answers the API in the browser (liveMock.ts), loaded only when asked for.
if (new URLSearchParams(window.location.search).has('mock')) {
  const m = await import('./liveMock');
  const o = m.mockOptsFromSearch(window.location.search);
  if (o) m.installMock(o);
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
