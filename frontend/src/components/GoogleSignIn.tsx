import React, { useEffect, useRef, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';

/*
 * Google's own "Sign in with Google" button (Google Identity Services).
 * Google gives the page an ID token; the server checks it and returns our sign-in token
 * (backend/services/google_auth.py). Auth.tsx passes the client id from /api/auth/config.
 */

declare global {
  interface Window {
    google?: any;
  }
}

const GSI_SRC = 'https://accounts.google.com/gsi/client';
let scriptPromise: Promise<void> | null = null;

function loadScript(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = GSI_SRC;
      s.async = true;
      s.defer = true;
      s.onload = () => resolve();
      s.onerror = () => {
        scriptPromise = null;
        reject(new Error('Could not reach Google'));
      };
      document.head.appendChild(s);
    });
  }
  return scriptPromise;
}

interface Props {
  clientId: string;
  onError: (message: string) => void;
  onBusy?: (busy: boolean) => void;
  /** Instead of signing in, hand the Google token to this (e.g. to link Google to the account). */
  onCredential?: (credential: string) => Promise<void>;
  text?: 'continue_with' | 'signin_with' | 'signup_with';
}

const GoogleSignIn: React.FC<Props> = ({ clientId, onError, onBusy, onCredential, text = 'continue_with' }) => {
  const { loginWithGoogle } = useAuth();
  const holder = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'unreachable'>('loading');

  useEffect(() => {
    let cancelled = false;
    loadScript()
      .then(() => {
        if (cancelled || !holder.current) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          ux_mode: 'popup',
          callback: async (response: { credential: string }) => {
            onBusy?.(true);
            try {
              await (onCredential || loginWithGoogle)(response.credential);
            } catch (err: any) {
              onError(err?.response?.data?.error || 'Google sign-in failed');
              onBusy?.(false);
            }
          },
        });
        window.google.accounts.id.renderButton(holder.current, {
          type: 'standard',
          theme: 'outline',
          size: 'large',
          text,
          shape: 'rectangular',
          logo_alignment: 'left',
          width: Math.min(400, holder.current.clientWidth || 320),
        });
        setState('ready');
      })
      .catch(() => !cancelled && setState('unreachable'));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="google-signin">
      <div ref={holder} className="google-signin-button" />
      {state === 'loading' && <div className="google-signin-note">Loading Google sign-in…</div>}
      {state === 'unreachable' && <div className="google-signin-note">Couldn't reach Google. Check your connection.</div>}
    </div>
  );
};

export default GoogleSignIn;
