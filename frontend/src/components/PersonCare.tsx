import React, { useState } from 'react';
import { Care, careAPI } from '../services/api';
import { DETAIL_FIELDS } from './detailFields';

/*
 * Below a person's details: for someone who has passed away, who looks after the profile
 * (the steward), open disputes and a way to raise one; for everyone, the change history
 * with undo. The server decides every permission (backend/services/stewardship.py).
 */

const LABELS: Record<string, string> = {
  firstName: 'First name',
  lastName: 'Last name',
  birthday: 'Birthday',
  birthDate: 'Birth date',
  deceased: 'Deceased',
  gender: 'Gender',
  bio: 'About',
  location: 'Location',
  photoUrl: 'Picture',
  ...Object.fromEntries(DETAIL_FIELDS.map((f) => [f.key, f.label])),
};
const labelOf = (field: string) => LABELS[field] || field;
const DISPUTABLE = ['firstName', 'lastName', 'birthday', ...DETAIL_FIELDS.map((f) => f.key)];

const show = (v: unknown) => {
  if (v === null || v === undefined || v === '') return 'blank';
  if (v === true) return 'yes';
  if (v === false) return 'no';
  return `“${String(v)}”`;
};
const when = (iso: string) => {
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`);
  return isNaN(d.getTime()) ? '' : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
};
const errorOf = (err: any, fallback: string) => err?.response?.data?.error || fallback;

interface Props {
  personId: string;
  firstName: string;
  care: Care;
  onCare: (care: Care) => void;
  /** a value on the profile may have changed (dispute accepted, change undone) */
  onPersonChanged: () => void;
}

const PersonCare: React.FC<Props> = ({ personId, firstName, care, onCare, onPersonChanged }) => {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [handTo, setHandTo] = useState('');
  const [raising, setRaising] = useState(false);
  const [field, setField] = useState('gotra');
  const [value, setValue] = useState('');
  const [note, setNote] = useState('');

  const run = async (call: () => Promise<{ data: Care }>, changesPerson = false) => {
    setBusy(true);
    setError('');
    try {
      const { data } = await call();
      onCare(data);
      if (changesPerson) onPersonChanged();
      return true;
    } catch (err) {
      setError(errorOf(err, 'That did not work. Please try again.'));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const raise = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    if (await run(() => careAPI.dispute(personId, field, value.trim(), note.trim()))) {
      setRaising(false);
      setValue('');
      setNote('');
    }
  };

  const others = care.relatives.filter((r) => r.userId !== care.steward?.userId);

  return (
    <div className="care">
      {care.applies && (
        <div className="care-block">
          <h4>Looking after {firstName}'s profile</h4>
          <p className="pics-muted">
            Only {firstName}'s children, grandchildren, siblings and spouse can change it.
            {care.me && ` You are their ${care.me.relation}.`}
          </p>
          <p>
            {care.steward ? (
              <>
                Steward: <strong>{care.isSteward ? 'you' : care.steward.name}</strong> ({care.steward.relation}). The
                steward settles disagreements.
              </>
            ) : (
              'No one looks after this profile yet.'
            )}
          </p>
          <div className="pics-row">
            {care.canTakeOver && (
              <button className="pics-btn pics-btn-soft" disabled={busy} onClick={() => run(() => careAPI.takeOver(personId))}>
                Look after this profile
              </button>
            )}
            {care.canHandOver && others.length > 0 && (
              <>
                <select className="pics-input" value={handTo} onChange={(e) => setHandTo(e.target.value)}>
                  <option value="">Hand over to…</option>
                  {others.map((r) => (
                    <option key={r.userId} value={r.userId}>
                      {r.name} ({r.relation})
                    </option>
                  ))}
                </select>
                <button
                  className="pics-btn pics-btn-quiet"
                  disabled={busy || !handTo}
                  onClick={() => run(() => careAPI.handOver(personId, handTo)).then(() => setHandTo(''))}
                >
                  Hand over
                </button>
              </>
            )}
          </div>

          {care.disputes.length > 0 && (
            <ul className="care-disputes">
              {care.disputes.map((d) => (
                <li key={d.id}>
                  <div>
                    <strong>{labelOf(d.field)}</strong> is disputed: the profile says {show(d.current)},{' '}
                    {d.mine ? 'you say' : `${d.byName} says`} {show(d.value)}.
                  </div>
                  {d.note && <div className="pics-muted">“{d.note}”</div>}
                  <div className="pics-row">
                    {d.canResolve && (
                      <>
                        <button
                          className="pics-btn pics-btn-soft"
                          disabled={busy}
                          onClick={() => run(() => careAPI.settle(personId, d.id, 'accept'), true)}
                        >
                          Use {show(d.value)}
                        </button>
                        <button
                          className="pics-btn pics-btn-quiet"
                          disabled={busy}
                          onClick={() => run(() => careAPI.settle(personId, d.id, 'keep'))}
                        >
                          Keep {show(d.current)}
                        </button>
                      </>
                    )}
                    {d.mine && (
                      <button
                        className="pics-btn pics-btn-quiet"
                        disabled={busy}
                        onClick={() => run(() => careAPI.settle(personId, d.id, 'withdraw'))}
                      >
                        Withdraw
                      </button>
                    )}
                    {!d.canResolve && (
                      <span className="pics-muted">
                        {d.needsAdmin ? 'The steward is part of this, so the site admin will decide.' : 'The steward will decide.'}
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}

          {care.canDispute &&
            (raising ? (
              <form className="details-form care-raise" onSubmit={raise}>
                <label>
                  <span>Which detail?</span>
                  <select value={field} onChange={(e) => setField(e.target.value)}>
                    {DISPUTABLE.map((k) => (
                      <option key={k} value={k}>
                        {labelOf(k)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>What should it say?</span>
                  <input value={value} maxLength={200} onChange={(e) => setValue(e.target.value)} />
                </label>
                <label>
                  <span>Why? (optional)</span>
                  <input value={note} maxLength={500} placeholder="e.g. as written in the family pothi" onChange={(e) => setNote(e.target.value)} />
                </label>
                <div className="pics-row">
                  <button className="pics-btn" type="submit" disabled={busy || !value.trim()}>
                    Raise it
                  </button>
                  <button className="pics-btn pics-btn-quiet" type="button" onClick={() => setRaising(false)}>
                    Cancel
                  </button>
                </div>
              </form>
            ) : (
              <button className="care-link" onClick={() => setRaising(true)}>
                Disagree with a detail?
              </button>
            ))}
        </div>
      )}

      {care.history.length > 0 && (
        <details className="care-block care-history">
          <summary>Change history ({care.history.length})</summary>
          <ul>
            {care.history.map((h) => (
              <li key={h.id}>
                <div>
                  <strong>{h.byName}</strong> {h.undoes ? 'undid a change' : 'changed'} · {when(h.at)}
                </div>
                {h.changes.map((c) => (
                  <div key={c.field} className="pics-muted">
                    {labelOf(c.field)}: {show(c.from)} → {show(c.to)}
                  </div>
                ))}
                {h.canUndo && (
                  <button className="care-link" disabled={busy} onClick={() => run(() => careAPI.undo(personId, h.id), true)}>
                    Undo
                  </button>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
      {error && <div className="pics-error">{error}</div>}
    </div>
  );
};

export default PersonCare;
