import React, { useEffect, useState } from 'react';
import { linkAPI, mergeAPI } from '../services/api';
import { LinkDetail, LinkReview, MergeSuggestion } from '../types/Person';
import VerificationBadge from './VerificationBadge';
import './ReviewLinks.css';

interface ReviewLinksProps {
  onClose: () => void;
  onChanged: () => void;
}

/** How a link reads from the signed-in person's side, e.g. "Mohan Sharma is your parent". */
const describe = (l: LinkDetail, myId: string) => {
  if (l.kind === 'spouse') {
    const other = l.from.id === myId ? l.to : l.to.id === myId ? l.from : null;
    if (other) return <><strong>{other.name}</strong> is your {l.status === 'previous' ? 'former spouse' : 'spouse'}</>;
    return <><strong>{l.from.name}</strong> and <strong>{l.to.name}</strong> are married</>;
  }
  if (l.to.id === myId) return <><strong>{l.from.name}</strong> is your parent</>;
  if (l.from.id === myId) return <><strong>{l.to.name}</strong> is your child</>;
  return <><strong>{l.from.name}</strong> is a parent of <strong>{l.to.name}</strong></>;
};

const errorText = (err: any) => err?.response?.data?.error || 'Something went wrong. Try again.';

const ReviewLinks: React.FC<ReviewLinksProps> = ({ onClose, onChanged }) => {
  const [review, setReview] = useState<LinkReview | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [citing, setCiting] = useState<string | null>(null);
  const [citation, setCitation] = useState('');
  const [openHistory, setOpenHistory] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await linkAPI.review();
      setReview(res.data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const act = async (key: string, fn: () => Promise<unknown>) => {
    setBusy(key);
    setError('');
    try {
      await fn();
      await load();
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  };

  const reject = (l: LinkDetail) => {
    const note = window.prompt(
      l.onYourProfile
        ? 'What is wrong with this link? (optional) It will leave your tree; you can restore it later.'
        : 'What is wrong with this link? (optional) The people on it will see your flag.'
    );
    if (note === null) return;
    act(l.id, () => linkAPI.reject(l.id, note || undefined));
  };

  const saveCitation = (l: LinkDetail) => {
    if (!citation.trim()) return;
    act(l.id, async () => {
      await linkAPI.cite(l.id, citation.trim());
      setCiting(null);
      setCitation('');
    });
  };

  const linkFooter = (l: LinkDetail) => (
    <>
      <div className="link-meta">
        <VerificationBadge verification={l.verification} />
        <span>{l.vouches} {l.vouches === 1 ? 'person vouches' : 'people vouch'}</span>
        {l.citation && <span className="link-citation">Source: {l.citation}</span>}
        {l.flags > 0 && <span className="link-flags">Flagged by {l.flags}</span>}
        {l.source === 'gramps-import' && <span>From your Gramps import</span>}
        <button className="link-text-btn" onClick={() => setOpenHistory(openHistory === l.id ? null : l.id)}>
          {openHistory === l.id ? 'Hide history' : 'History'}
        </button>
        {!l.citation && citing !== l.id && l.state !== 'disputed' && (
          <button className="link-text-btn" onClick={() => { setCiting(l.id); setCitation(''); }}>
            Add a source
          </button>
        )}
      </div>
      {citing === l.id && (
        <div className="cite-row">
          <input
            autoFocus
            value={citation}
            onChange={(e) => setCitation(e.target.value)}
            placeholder="e.g. 1952 marriage certificate, family Bible"
            onKeyDown={(e) => e.key === 'Enter' && saveCitation(l)}
          />
          <button className="btn-small primary" disabled={!citation.trim() || busy === l.id} onClick={() => saveCitation(l)}>
            Save
          </button>
          <button className="btn-small" onClick={() => setCiting(null)}>Cancel</button>
        </div>
      )}
      {openHistory === l.id && (
        <ul className="link-history">
          {l.history.map((h, i) => (
            <li key={i}>
              {new Date(h.at + 'Z').toLocaleDateString()} · {h.by === 'you' ? 'You' : h.by === 'someone' ? 'A relative' : 'System'}{' '}
              {h.action}
              {h.note ? `: ${h.note}` : ''}
            </li>
          ))}
        </ul>
      )}
    </>
  );

  const mergeRow = (s: MergeSuggestion) => {
    const key = `${s.keep.id}:${s.duplicate.id}`;
    return (
      <div key={key} className="review-item">
        <div className="review-text">
          <strong>{s.duplicate.name}</strong>
          {s.duplicate.birthday && ` (born ${s.duplicate.birthday})`} may be the same person as{' '}
          <strong>{s.keep.isYou ? 'you' : s.keep.name}</strong>
          {!s.keep.isYou && s.keep.birthday && ` (born ${s.keep.birthday})`}.
          <div className="review-reasons">{s.reasons.join(' · ')}</div>
          <div className="review-reasons">
            Merging keeps {s.keep.isYou ? 'your profile' : `${s.keep.name}'s profile`} and moves the other record's{' '}
            {s.duplicate.links} {s.duplicate.links === 1 ? 'link' : 'links'} onto it.
          </div>
        </div>
        <div className="review-actions">
          <button className="btn-small primary" disabled={busy === key}
            onClick={() => act(key, () => mergeAPI.approve(s.keep.id, s.duplicate.id))}>
            Same person, merge
          </button>
          <button className="btn-small" disabled={busy === key}
            onClick={() => act(key, () => mergeAPI.dismiss(s.keep.id, s.duplicate.id))}>
            Different people
          </button>
        </div>
      </div>
    );
  };

  const myId = review?.personId || '';
  const empty =
    review && !review.error &&
    review.toAnswer.length + review.competing.length + review.flagged.length +
      review.disputed.length + review.mergeSuggestions.length === 0;

  return (
    <div className="review-overlay" onClick={onClose}>
      <div className="review-modal" onClick={(e) => e.stopPropagation()}>
        <div className="review-header">
          <h2>Review my links</h2>
          <button className="review-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        {loading && <p className="review-muted">Loading…</p>}
        {error && <div className="review-error">{error}</div>}
        {review?.error && <p className="review-muted">{review.error}</p>}

        {review && !review.error && (
          <>
            <div className="review-summary">
              {(['confirmed', 'pending', 'unverified'] as const).map((v) => (
                <span key={v}>
                  <VerificationBadge verification={v} /> {review.summary[v] || 0}
                </span>
              ))}
              <span className="review-muted">links on your profile</span>
            </div>

            {empty && <p className="review-muted">Nothing needs your attention right now.</p>}

            {review.competing.length > 0 && (
              <section>
                <h3>Competing parents</h3>
                <p className="review-muted">Someone proposed a different parent. Nothing changes until you choose.</p>
                {review.competing.map((l) => (
                  <div key={l.id} className="review-item">
                    <div className="review-text">
                      For <strong>{l.to.id === myId ? 'you' : l.to.name}</strong>:{' '}
                      <strong>{l.currentParent?.name || 'no one'}</strong> (current) or{' '}
                      <strong>{l.from.name}</strong> (proposed)?
                    </div>
                    <div className="review-actions">
                      <button className="btn-small" disabled={busy === l.id}
                        onClick={() => act(l.id, () => linkAPI.resolve(l.id, 'current'))}>
                        Keep {l.currentParent?.name.split(' ')[0] || 'current'}
                      </button>
                      <button className="btn-small primary" disabled={busy === l.id}
                        onClick={() => act(l.id, () => linkAPI.resolve(l.id, 'proposed'))}>
                        Choose {l.from.name.split(' ')[0]}
                      </button>
                    </div>
                  </div>
                ))}
              </section>
            )}

            {review.toAnswer.length > 0 && (
              <section>
                <h3>Is this right?</h3>
                <p className="review-muted">Links on your profile you haven't confirmed yet.</p>
                {review.toAnswer.map((l) => (
                  <div key={l.id} className="review-item">
                    <div className="review-text">{describe(l, myId)}</div>
                    <div className="review-actions">
                      <button className="btn-small primary" disabled={busy === l.id}
                        onClick={() => act(l.id, () => linkAPI.confirm(l.id))}>
                        Yes, confirm
                      </button>
                      <button className="btn-small danger" disabled={busy === l.id} onClick={() => reject(l)}>
                        Not right
                      </button>
                    </div>
                    {linkFooter(l)}
                  </div>
                ))}
              </section>
            )}

            {review.flagged.length > 0 && (
              <section>
                <h3>Flagged by relatives</h3>
                {review.flagged.map((l) => (
                  <div key={l.id} className="review-item">
                    <div className="review-text">{describe(l, myId)}</div>
                    <div className="review-actions">
                      <button className="btn-small" disabled={busy === l.id}
                        onClick={() => act(l.id, () => linkAPI.confirm(l.id))}>
                        It's right
                      </button>
                      <button className="btn-small danger" disabled={busy === l.id} onClick={() => reject(l)}>
                        Remove it
                      </button>
                    </div>
                    {linkFooter(l)}
                  </div>
                ))}
              </section>
            )}

            {review.mergeSuggestions.length > 0 && (
              <section>
                <h3>Possible duplicates</h3>
                <p className="review-muted">Records in your family that might be the same person. Nothing merges unless you say so.</p>
                {review.mergeSuggestions.map(mergeRow)}
              </section>
            )}

            {review.disputed.length > 0 && (
              <section>
                <h3>Rejected links</h3>
                <p className="review-muted">Kept out of your tree. Restore one if it was a mistake.</p>
                {review.disputed.map((l) => (
                  <div key={l.id} className="review-item muted">
                    <div className="review-text">{describe(l, myId)}</div>
                    <div className="review-actions">
                      <button className="btn-small" disabled={busy === l.id}
                        onClick={() => act(l.id, () => linkAPI.restore(l.id))}>
                        Restore
                      </button>
                    </div>
                    {linkFooter(l)}
                  </div>
                ))}
              </section>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default ReviewLinks;
