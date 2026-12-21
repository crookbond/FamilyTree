import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    {import.meta.env.VITE_APP_ENV === 'test' && <style>{'body { padding-bottom: 28px; }'}</style>}
    {import.meta.env.VITE_APP_ENV === 'test' && (
      <div
        style={{
          position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 2000, padding: '4px 0',
          background: '#d97706', color: '#fff', textAlign: 'center', fontSize: 12, fontWeight: 700,
          letterSpacing: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
          paddingBottom: 'max(4px, env(safe-area-inset-bottom))',
        }}
      >
        TEST ENVIRONMENT · test database, not your real family tree
      </div>
    )}
    <App />
  </React.StrictMode>,
)
