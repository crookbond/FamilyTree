import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { inviteAPI } from '../services/api';
import './Auth.css';

interface Props {
  onStarted: () => void;
}

/**
 * For an account with no profile: start your own tree. Nobody can search the tree and claim
 * someone; to join a tree where a relative already added you, open the invite link they send.
 */
const StartTree: React.FC<Props> = ({ onStarted }) => {
  const { user, logout } = useAuth();
  const [first, setFirst] = useState(user?.firstName || '');
  const [last, setLast] = useState(user?.lastName || '');
  const [gender, setGender] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const start = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!first.trim()) return;
    setBusy(true);
    setError('');
    try {
      await inviteAPI.startTree({ firstName: first.trim(), lastName: last.trim(), gender: gender || undefined });
      onStarted();
    } catch (err: any) {
      setError(err.response?.data?.error || 'Could not start your tree. Please try again.');
      setBusy(false);
    }
  };

  return (
    <div className="auth-container">
      <div className="auth-box">
        <h2>Start your family tree</h2>
        <p className="auth-lead">
          Has a relative already added you to their tree? Ask them for an invite link and open it: you'll join their
          tree as yourself. Or start your own tree now; it can be joined with theirs later.
        </p>
        <form className="phone-name" onSubmit={start}>
          <input placeholder="First name" value={first} maxLength={60} onChange={(e) => setFirst(e.target.value)} />
          <input placeholder="Last name" value={last} maxLength={60} onChange={(e) => setLast(e.target.value)} />
          <select value={gender} onChange={(e) => setGender(e.target.value)} aria-label="Gender">
            <option value="">Gender (optional)</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
          </select>
          <button type="submit" className="phone-btn" disabled={busy || !first.trim()}>
            {busy ? 'Starting…' : 'Start my tree'}
          </button>
        </form>
        {error && <div className="error-message">{error}</div>}
        <button type="button" className="link-button" onClick={logout}>
          Sign out
        </button>
      </div>
    </div>
  );
};

export default StartTree;
