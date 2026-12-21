import React, { useEffect, useRef, useState } from 'react';
import type { ConfirmationResult, RecaptchaVerifier } from 'firebase/auth';
import { FirebaseWebConfig } from '../services/api';

/*
 * Sign in with a phone number: Firebase texts a code, the person types it in, and Firebase
 * gives us an ID token, which onToken sends to our server. Firebase is loaded only when this
 * is shown, so it costs nothing for people who use Google.
 *
 * Used on the sign-in page, and in Edit Profile to add a phone to the signed-in account.
 */

interface Props {
  config: FirebaseWebConfig;
  onToken: (idToken: string) => Promise<void>;
  submitLabel?: string;
}

const COUNTRIES = [
  { code: '+91', label: 'India +91' },
  { code: '+1', label: 'US/Canada +1' },
  { code: '+44', label: 'UK +44' },
  { code: '+971', label: 'UAE +971' },
  { code: '+61', label: 'Australia +61' },
  { code: '+65', label: 'Singapore +65' },
  { code: '+977', label: 'Nepal +977' },
];

const errorText = (err: any): string => {
  const code: string = err?.code || '';
  if (code.includes('invalid-phone-number')) return 'That phone number does not look right.';
  if (code.includes('invalid-verification-code')) return 'That code is not right. Check the text and try again.';
  if (code.includes('code-expired')) return 'That code has expired. Send a new one.';
  if (code.includes('too-many-requests')) return 'Too many tries. Please wait a while and try again.';
  if (code.includes('quota-exceeded')) return 'We cannot send more codes right now. Please try later.';
  if (code.includes('operation-not-allowed')) return 'We cannot send texts to that country yet.';
  if (code.includes('captcha')) return 'The robot check failed. Please reload the page and try again.';
  return err?.response?.data?.error || err?.message || 'Something went wrong. Please try again.';
};

const PhoneSignIn: React.FC<Props> = ({ config, onToken, submitLabel = 'Sign in' }) => {
  const [country, setCountry] = useState('+91');
  const [number, setNumber] = useState('');
  const [code, setCode] = useState('');
  const [step, setStep] = useState<'number' | 'code'>('number');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const confirmation = useRef<ConfirmationResult | null>(null);
  const verifier = useRef<RecaptchaVerifier | null>(null);
  const holder = useRef<HTMLDivElement>(null);

  useEffect(
    () => () => {
      verifier.current?.clear();
      verifier.current = null;
    },
    []
  );

  const auth = async () => {
    const [{ initializeApp, getApps }, fbAuth] = await Promise.all([import('firebase/app'), import('firebase/auth')]);
    const app = getApps()[0] || initializeApp({ ...config, appId: config.appId || undefined });
    return { fbAuth, auth: fbAuth.getAuth(app) };
  };

  const fullNumber = () => {
    const digits = number.replace(/\D/g, '').replace(/^0+/, '');
    return number.trim().startsWith('+') ? '+' + number.replace(/\D/g, '') : country + digits;
  };

  const sendCode = async (e: React.FormEvent) => {
    e.preventDefault();
    const phone = fullNumber();
    if (!/^\+[1-9]\d{6,14}$/.test(phone)) {
      setError('Enter your mobile number, for example 98765 43210.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const { fbAuth, auth: a } = await auth();
      if (!verifier.current && holder.current) {
        // A fresh box each time: after clear(), reCAPTCHA refuses to render into the same element again
        holder.current.replaceChildren();
        const box = document.createElement('div');
        holder.current.appendChild(box);
        verifier.current = new fbAuth.RecaptchaVerifier(a, box, { size: 'invisible' });
      }
      confirmation.current = await fbAuth.signInWithPhoneNumber(a, phone, verifier.current!);
      setStep('code');
    } catch (err) {
      verifier.current?.clear();
      verifier.current = null;
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const confirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirmation.current) return;
    setBusy(true);
    setError('');
    try {
      const result = await confirmation.current.confirm(code.trim());
      const idToken = await result.user.getIdToken();
      await onToken(idToken);
      // our server keeps its own sign-in; Firebase's session isn't needed after this
      const { auth: a } = await auth();
      await a.signOut();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="phone-signin">
      {step === 'number' ? (
        <form onSubmit={sendCode}>
          <label className="phone-label" htmlFor="phone-number">
            Mobile number
          </label>
          <div className="phone-row">
            <select aria-label="Country code" value={country} onChange={(e) => setCountry(e.target.value)} disabled={busy}>
              {COUNTRIES.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.label}
                </option>
              ))}
            </select>
            <input
              id="phone-number"
              type="tel"
              inputMode="tel"
              autoComplete="tel-national"
              placeholder="98765 43210"
              value={number}
              onChange={(e) => setNumber(e.target.value)}
              disabled={busy}
            />
          </div>
          <button type="submit" className="phone-btn" disabled={busy || !number.trim()}>
            {busy ? 'Sending…' : 'Text me a code'}
          </button>
        </form>
      ) : (
        <form onSubmit={confirm}>
          <label className="phone-label" htmlFor="phone-code">
            Enter the 6-digit code sent to {fullNumber()}
          </label>
          <input
            id="phone-code"
            className="phone-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
            disabled={busy}
            autoFocus
          />
          <button type="submit" className="phone-btn" disabled={busy || code.length < 6}>
            {busy ? 'Checking…' : submitLabel}
          </button>
          <button
            type="button"
            className="phone-link"
            disabled={busy}
            onClick={() => {
              setStep('number');
              setCode('');
              setError('');
            }}
          >
            Use a different number
          </button>
        </form>
      )}
      <div ref={holder} />
      {error && <div className="error-message">{error}</div>}
    </div>
  );
};

export default PhoneSignIn;
