import React, { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Care, careAPI, personAPI } from '../services/api';
import PersonCare from './PersonCare';
import InviteBox from './InviteBox';
import { Person } from '../types/Person';
import { DEATH_DATE, DETAIL_FIELDS, Details, detailsOf } from './detailFields';

/*
 * Details tab of the person sheet: name, gender, birthday, place of birth, death, maiden name, native village,
 * gotra, occupation. All optional. The profile's owner edits them; family may edit an
 * unclaimed profile, and for someone who has passed away only their children, grandchildren,
 * siblings and spouse (the server decides; see PersonCare for steward, disputes, history).
 */

interface Props {
  personId: string;
  onChanged?: () => void;
}

const errorOf = (err: any, fallback: string) => err?.response?.data?.error || fallback;

// Name, gender and birthday, edited here too so a placeholder like "Unknown Sharma" can be named
type Basics = { firstName: string; lastName: string; gender: string; birthday: string };
const NO_BASICS: Basics = { firstName: '', lastName: '', gender: '', birthday: '' };
const GENDERS = ['Male', 'Female', 'Other'];
const genderOf = (g?: string) => GENDERS.find((x) => x.toLowerCase() === (g || '').toLowerCase()) || '';

const PersonDetails: React.FC<Props> = ({ personId, onChanged }) => {
  const { user } = useAuth();
  const [person, setPerson] = useState<Person | null>(null);
  const [form, setForm] = useState<Details | null>(null);
  const [basics, setBasics] = useState<Basics>(NO_BASICS);
  const [deceased, setDeceased] = useState(false);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [care, setCare] = useState<Care | null>(null);

  const loadCare = () =>
    careAPI
      .get(personId)
      .then(({ data }) => setCare(data))
      .catch(() => setCare(null));
  const loadPerson = () =>
    personAPI
      .getById(personId)
      .then(({ data }) => setPerson(data))
      .catch((err) => setError(errorOf(err, 'Could not load details')));

  useEffect(() => {
    setPerson(null);
    setCare(null);
    setEditing(false);
    loadPerson();
    loadCare();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [personId]);

  if (error && !person) return <div className="pics-error">{error}</div>;
  if (!person) return <div className="pics-muted">Loading…</div>;

  const canEdit = care ? care.canEdit : !person.claimedBy || person.claimedBy === user?.id;
  const shown = detailsOf(person);
  const born = person.birthday || person.birthDate;
  const filled = DETAIL_FIELDS.filter((f) => shown[f.key]);

  const startEdit = () => {
    setForm(shown);
    setBasics({
      firstName: person.firstName || '',
      lastName: person.lastName || '',
      gender: genderOf(person.gender),
      birthday: person.birthday || '',
    });
    setDeceased(!!person.deceased);
    setError('');
    setEditing(true);
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    if (!basics.firstName.trim()) {
      setError('First name is needed');
      return;
    }
    const death = form.deathDate.trim();
    if (death && !DEATH_DATE.test(death)) {
      setError('Date of death must look like 1950, 1950-04 or 1950-04-21');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const trimmed = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim()]));
      const hasDeath = !!(trimmed.deathDate || trimmed.deathPlace);
      const { data } = await personAPI.update(personId, {
        ...(trimmed as Partial<Person>),
        firstName: basics.firstName.trim(),
        lastName: basics.lastName.trim(),
        birthday: basics.birthday,
        ...(basics.gender ? { gender: basics.gender as Person['gender'] } : {}),
        deceased: deceased || hasDeath,
      });
      setPerson(data);
      setEditing(false);
      loadCare();
      onChanged?.();
    } catch (err) {
      setError(errorOf(err, 'Could not save'));
    } finally {
      setSaving(false);
    }
  };

  if (editing && form) {
    return (
      <form className="details-form" onSubmit={save}>
        <label>
          <span>First name</span>
          <input value={basics.firstName} maxLength={100} required
            onChange={(e) => setBasics({ ...basics, firstName: e.target.value })} />
        </label>
        <label>
          <span>Surname</span>
          <input value={basics.lastName} maxLength={100}
            onChange={(e) => setBasics({ ...basics, lastName: e.target.value })} />
        </label>
        <label>
          <span>Gender</span>
          <select value={basics.gender} onChange={(e) => setBasics({ ...basics, gender: e.target.value })}>
            <option value="">Not set</option>
            {GENDERS.map((g) => (
              <option key={g} value={g}>{g}</option>
            ))}
          </select>
        </label>
        <label>
          <span>Date of birth</span>
          <input type="date" value={basics.birthday}
            onChange={(e) => setBasics({ ...basics, birthday: e.target.value })} />
        </label>
        <label className="details-check">
          <input
            type="checkbox"
            checked={deceased || !!(form.deathDate.trim() || form.deathPlace.trim())}
            disabled={!!(form.deathDate.trim() || form.deathPlace.trim())}
            onChange={(e) => setDeceased(e.target.checked)}
          />
          <span>Deceased (has passed away)</span>
        </label>
        {DETAIL_FIELDS.map((f) => (
          <label key={f.key}>
            <span>{f.label}</span>
            <input
              value={form[f.key]}
              maxLength={200}
              placeholder={f.placeholder}
              onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
            />
          </label>
        ))}
        <p className="pics-muted">Only the first name is needed.</p>
        {error && <div className="pics-error">{error}</div>}
        <div className="pics-row">
          <button className="pics-btn" type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save'}
          </button>
          <button className="pics-btn pics-btn-quiet" type="button" disabled={saving} onClick={() => setEditing(false)}>
            Cancel
          </button>
        </div>
      </form>
    );
  }

  return (
    <section>
      <dl className="details-list">
        <dt>Status</dt>
        <dd>{person.deceased ? 'Deceased †' : 'Living'}</dd>
        {born && (
          <>
            <dt>Born</dt>
            <dd>{born}</dd>
          </>
        )}
        {filled.map((f) => (
          <React.Fragment key={f.key}>
            <dt>{f.label}</dt>
            <dd>{shown[f.key]}</dd>
          </React.Fragment>
        ))}
      </dl>
      {!born && !filled.length && !person.deceased && <p className="pics-muted">No other details yet.</p>}
      {canEdit ? (
        <div className="pics-row">
          <button className="pics-btn" onClick={startEdit}>
            Edit
          </button>
        </div>
      ) : (
        <p className="pics-locked">
          {care?.applies
            ? `🔒 Only ${person.firstName}'s children, grandchildren, siblings or spouse can change this profile`
            : '🔒 Only the person who owns this profile can change these details'}
        </p>
      )}
      {!person.claimedBy && !person.deceased && <InviteBox personId={personId} firstName={person.firstName} />}
      {care && (
        <PersonCare
          personId={personId}
          firstName={person.firstName}
          care={care}
          onCare={setCare}
          onPersonChanged={() => {
            loadPerson();
            onChanged?.();
          }}
        />
      )}
    </section>
  );
};

export default PersonDetails;
