import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './index.css';

window.addEventListener('vite:preloadError', (event) => {
  event.preventDefault();
  window.location.reload();
});

if (window.location.pathname.includes('/component/') && window.parent !== window) {
  window.parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:componentReady', apiVersion: 1 }, '*');
  window.parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setFrameHeight', height: window.innerHeight || 900 }, '*');
}

if ('serviceWorker' in navigator && !window.location.pathname.includes('/component/')) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('./sw.js').catch(() => {});
  });
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
