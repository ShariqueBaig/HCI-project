import { Component, StrictMode, type ErrorInfo, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App.tsx';

class AppErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[Aura] UI render failed', error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <main style={{ minHeight: '100vh', padding: 32, background: '#f8f6f2', color: '#172033', fontFamily: 'Segoe UI, sans-serif' }}>
          <section style={{ maxWidth: 560, margin: '12vh auto', padding: 24, border: '1px solid #cbd5e1', borderRadius: 16, background: '#fff' }}>
            <h1 style={{ margin: '0 0 8px', fontSize: 20 }}>Aura could not display this screen</h1>
            <p style={{ margin: '0 0 18px', lineHeight: 1.5 }}>
              Your study recording may still be running. Reload the Aura view to reconnect; do not start the block again.
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              style={{ padding: '9px 15px', border: 0, borderRadius: 9, background: '#2451d6', color: '#fff', cursor: 'pointer' }}
            >
              Reload Aura view
            </button>
          </section>
        </main>
      );
    }
    return this.props.children;
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AppErrorBoundary>
      <App />
    </AppErrorBoundary>
  </StrictMode>,
);
