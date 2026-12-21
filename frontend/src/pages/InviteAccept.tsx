import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { inviteAPI, InviteInfo } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import Auth from '../components/Auth';
import '../components/Auth.css';
import './InviteAccept.css';
import { appPath } from '../basePath';

/**
 * Opening an invite link: see who invited you and as whom, sign in, and say "yes, this is me".
 * With no profile yet you become that person; with your own tree, your profile is joined into
 * theirs and the people you added come along (rules: backend/services/invites.py).
 */
const InviteAccept: React.FC = () => {
  const { token = '' } = useParams<{ token: string }>();
  const { user } = useAuth();
  const [info, setInfo] = useState<InviteInfo | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    setError('');
    inviteAPI
      .info(token)
      .then(({ data }) => live && setInfo(data))
      .catch((err) => live && setError(err.response?.data?.error || 'This invite link is not valid.'));
    return () => {
      live = false;
    };
  }, [token, user?.id]);

  const accept = async () => {
    setBusy(true);
    setError('');
    try {
      await inviteAPI.accept(token);
      window.location.href = appPath('/dashboard'); // a fresh start, now as this person
    } catch (err: any) {
      setError(err.response?.data?.error || 'Could not accept the invite. Please try again.');
      setBusy(false);
    }
  };

  if (error && !info) {
    return (
      <div className="auth-container">
        <div className="auth-box">
          <h2>Invite</h2>
          <p className="auth-lead">{error}</p>
          <Link to="/">Go to the family tree</Link>
        </div>
      </div>
    );
  }
  if (!info) {
    return <div className="loading-screen">Loading…</div>;
  }

  const header = (
    <div className="invite-head">
      <p className="invite-from">{info.invitedBy} invited you to the family tree</p>
      <h2>Are you {info.personName}?</h2>
    </div>
  );

  if (!user) {
    return (
      <div className="invite-page">
        {header}
        <p className="invite-note">Sign in first; then you can say it's you.</p>
        <Auth />
      </div>
    );
  }

  const yours = info.yourProfile;
  return (
    <div className="auth-container">
      <div className="auth-box">
        {header}
        {info.mode === 'merge' && yours && yours.links > 0 ? (
          <p className="auth-lead">
            You already started a tree as <strong>{yours.name}</strong>. Saying yes joins your profile with{' '}
            <strong>{info.personName}</strong> in their tree, and the {yours.links === 1 ? 'person' : 'people'} you
            added come along.
          </p>
        ) : (
          <p className="auth-lead">
            Saying yes makes you <strong>{info.personName}</strong> in the family tree, with everyone your family has
            already added around you.
          </p>
        )}
        <div className="invite-actions">
          <button className="phone-btn" onClick={accept} disabled={busy}>
            {busy ? 'Joining…' : `Yes, I am ${info.personName.split(' ')[0]}`}
          </button>
          <Link className="invite-no" to="/">
            No, that's not me
          </Link>
        </div>
        {error && <div className="error-message">{error}</div>}
      </div>
    </div>
  );
};

export default InviteAccept;
