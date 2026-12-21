import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { authAPI, AuthConfig } from '../services/api';
import GoogleSignIn from './GoogleSignIn';
import PhoneSignIn from './PhoneSignIn';
import { useAuth } from '../contexts/AuthContext';
import PasswordAuth from './PasswordAuth';
import './Auth.css';

/*
 * Sign in with Google, or with a phone number (a texted code, through Firebase). No passwords
 * are stored. A new Google user gets an account straight away; a new phone number is asked
 * for a name first. Either claims the profile family made for that email or phone, if any.
 * Test servers (PASSWORD_LOGIN on) also show the email + password form for seeded test accounts.
 */
const Auth: React.FC = () => {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { loginWithPhone } = useAuth();
  const [pendingToken, setPendingToken] = useState<string | null>(null);
  const [first, setFirst] = useState('');
  const [last, setLast] = useState('');
  const [saving, setSaving] = useState(false);

  const onPhoneToken = async (idToken: string) => {
    if ((await loginWithPhone(idToken)) === 'needName') setPendingToken(idToken);
  };

  const finishNewAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pendingToken || !first.trim()) return;
    setSaving(true);
    setError('');
    try {
      await loginWithPhone(pendingToken, first.trim(), last.trim());
    } catch (err: any) {
      setError(err?.response?.data?.error || 'Could not make your account. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    authAPI
      .config()
      .then(({ data }) => setConfig(data))
      .catch(() => setUnreachable(true));
  }, []);

  if (pendingToken) {
    return (
      <div className="auth-container">
        <div className="auth-box">
          <h2>Welcome!</h2>
          <p className="auth-lead">Your number is confirmed. What is your name?</p>
          <form className="phone-name" onSubmit={finishNewAccount}>
            <input placeholder="First name" value={first} maxLength={60} onChange={(e) => setFirst(e.target.value)} autoFocus />
            <input placeholder="Last name" value={last} maxLength={60} onChange={(e) => setLast(e.target.value)} />
            <button type="submit" className="phone-btn" disabled={saving || !first.trim()}>
              {saving ? 'Making your account…' : 'Continue'}
            </button>
          </form>
          {error && <div className="error-message">{error}</div>}
        </div>
      </div>
    );
  }

  return (
    <div className="auth-container">
      <div className="auth-box">
        <h2>Build your family connections</h2>
        <p className="auth-lead">
          Sign in with Google{config?.firebase ? ' or your mobile number' : ''}. New here? The same steps make your account.
        </p>

        {unreachable && <div className="error-message">Can't reach the server. Please try again in a moment.</div>}
        {config && !config.googleClientId && (
          <div className="google-signin-note">Google sign-in isn't set up on this server yet.</div>
        )}
        {config?.googleClientId && (
          <GoogleSignIn clientId={config.googleClientId} onError={setError} onBusy={setBusy} />
        )}
        {busy && <div className="google-signin-note">Signing you in…</div>}
        {error && <div className="error-message">{error}</div>}

        {config?.firebase && (
          <>
            <div className="divider">
              <span>OR</span>
            </div>
            <PhoneSignIn config={config.firebase} onToken={onPhoneToken} />
          </>
        )}

        <p className="auth-fineprint">
          We only receive your name and email address from Google, never your Google password.
          {config?.firebase && ' With a phone, we keep only the number; Firebase sends and checks the code.'}
          {' '}<Link to="/privacy">Privacy policy</Link>
        </p>

        {config?.passwordLogin && (
          <>
            <div className="divider">
              <span>TEST SERVER</span>
            </div>
            <PasswordAuth />
          </>
        )}
      </div>
    </div>
  );
};

export default Auth;
