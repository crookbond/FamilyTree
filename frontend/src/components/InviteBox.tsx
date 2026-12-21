import React, { useEffect, useState } from 'react';
import { inviteAPI, InviteLink } from '../services/api';
import { appPath } from '../basePath';

interface Props {
  personId: string;
  firstName: string;
}

/**
 * "Invite them": a one-time link that lets this person join the tree as themselves. Shown only to
 * whoever may invite them (who added them, or a parent, child, sibling or spouse with an account).
 */
const InviteBox: React.FC<Props> = ({ personId, firstName }) => {
  const [allowed, setAllowed] = useState(false);
  const [link, setLink] = useState<InviteLink | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let live = true;
    setLink(null);
    inviteAPI
      .check(personId)
      .then(({ data }) => live && setAllowed(data.canInvite))
      .catch(() => live && setAllowed(false));
    return () => {
      live = false;
    };
  }, [personId]);

  if (!allowed) return null;

  const url = link ? `${window.location.origin}${appPath(`/invite/${link.token}`)}` : '';
  const message = `${firstName}, join our family tree as yourself: ${url}`;
  const until = link ? new Date(link.expiresAt * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';

  const make = async () => {
    setBusy(true);
    setError('');
    try {
      const { data } = await inviteAPI.create(personId);
      setLink(data);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Could not make an invite. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt('Copy this link', url);
    }
  };

  const share = async () => {
    try {
      await navigator.share({ title: 'Our family tree', text: message, url });
    } catch {
      /* closed the share sheet */
    }
  };

  return (
    <div className="invite-box">
      <h4>Invite {firstName}</h4>
      {!link ? (
        <>
          <p className="pics-muted">
            Send {firstName} a link so they can join as themselves. Only someone with the link can become {firstName}.
          </p>
          <button className="pics-btn" onClick={make} disabled={busy}>
            {busy ? 'Making a link…' : `Invite ${firstName}`}
          </button>
        </>
      ) : (
        <>
          <input className="invite-url" readOnly value={url} onFocus={(e) => e.target.select()} />
          <div className="pics-row">
            {typeof navigator.share === 'function' && (
              <button className="pics-btn" onClick={share}>
                Share…
              </button>
            )}
            <a className="pics-btn pics-btn-soft" href={`https://wa.me/?text=${encodeURIComponent(message)}`} target="_blank" rel="noreferrer">
              WhatsApp
            </a>
            <button className="pics-btn pics-btn-quiet" onClick={copy}>
              {copied ? 'Copied' : 'Copy link'}
            </button>
          </div>
          <p className="pics-muted">Works once, until {until}. Anyone you send it to can become {firstName}, so send it only to them.</p>
        </>
      )}
      {error && <p className="pics-locked">{error}</p>}
    </div>
  );
};

export default InviteBox;
