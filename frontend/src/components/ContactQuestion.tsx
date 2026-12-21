import React, { useEffect, useState } from 'react';
import { contactMatchAPI, ContactNote, ContactQuestion as Question } from '../services/api';
import { appPath } from '../basePath';
import './ContactQuestion.css';

/**
 * Asks, once, "Is this you?" when a relative recorded this person's verified phone number or
 * email on a profile in their family (rules: backend/services/contact_match.py). Also tells
 * whoever recorded a number that its owner said it isn't them.
 */
const ContactQuestion: React.FC = () => {
  const [questions, setQuestions] = useState<Question[]>([]);
  const [notes, setNotes] = useState<ContactNote[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState('');

  useEffect(() => {
    contactMatchAPI
      .list()
      .then((r) => {
        setQuestions(r.data.questions || []);
        setNotes(r.data.notes || []);
      })
      .catch(() => undefined); // nothing to ask is the usual case; never block the app
  }, []);

  const q = questions[0];
  const note = !q ? notes[0] : undefined;
  if (done) {
    return (
      <div className="cq-overlay">
        <div className="cq-box" role="dialog" aria-live="polite">
          <p className="cq-text">{done}</p>
        </div>
      </div>
    );
  }
  if (!q && !note) return null;

  const answer = async (yes: boolean) => {
    setBusy(true);
    setError('');
    try {
      await contactMatchAPI.answer(q!.id, yes);
      if (yes) {
        setDone(`Done: you're now in ${q!.addedBy === 'A relative' ? 'the' : q!.addedBy + "'s"} family. Opening it…`);
        setTimeout(() => (window.location.href = appPath('/dashboard')), 1800);
        return;
      }
      setQuestions((list) => list.slice(1));
    } catch (e: any) {
      setError(e?.response?.data?.error || 'That did not work. Please try again.');
      if (e?.response?.status === 410 || e?.response?.status === 409) setQuestions((list) => list.slice(1));
    } finally {
      setBusy(false);
    }
  };

  const dismiss = async () => {
    setNotes((list) => list.slice(1));
    contactMatchAPI.seen(note!.id).catch(() => undefined);
  };

  const what = (via: 'phone' | 'email') => (via === 'phone' ? 'phone number' : 'email address');

  return (
    <div className="cq-overlay">
      <div className="cq-box" role="dialog" aria-labelledby="cq-title">
        {q ? (
          <>
            <h2 id="cq-title">Is this you?</h2>
            <p className="cq-text">
              <strong>{q.addedBy}</strong> added your {what(q.via)} to <strong>{q.personName}</strong> in
              their family.
            </p>
            <p className="cq-small">
              {q.willMerge
                ? `If this is you, your profile and the people you added join ${q.personName}'s, and you will see both families.`
                : `If this is you, you become ${q.personName} and join that family.`}
            </p>
            {error && <p className="cq-error">{error}</p>}
            <div className="cq-actions">
              <button className="cq-yes" disabled={busy} onClick={() => answer(true)}>
                Yes, that's me
              </button>
              <button className="cq-no" disabled={busy} onClick={() => answer(false)}>
                No, not me
              </button>
            </div>
          </>
        ) : (
          <>
            <h2 id="cq-title">Please check a {what(note!.via)}</h2>
            <p className="cq-text">
              The {what(note!.via)} you added to <strong>{note!.personName}</strong> belongs to someone who
              says they are not {note!.personName}. You may want to correct it.
            </p>
            <div className="cq-actions">
              <button className="cq-yes" onClick={dismiss}>
                OK
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default ContactQuestion;
