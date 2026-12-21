import React, { useState, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Person } from '../types/Person';
import { authAPI, AuthConfig, LinkResult, OtherAccount, personAPI } from '../services/api';
import GoogleSignIn from './GoogleSignIn';
import PhoneSignIn from './PhoneSignIn';
import PhotoUpload from './PhotoUpload';
import { DEATH_DATE, DETAIL_FIELDS, detailsOf } from './detailFields';
import './EditProfile.css';

interface EditProfileProps {
  onClose: () => void;
  onProfileUpdated: () => void;
}

const EditProfile: React.FC<EditProfileProps> = ({ onClose, onProfileUpdated }) => {
  const { user, startSession } = useAuth();
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [linkMsg, setLinkMsg] = useState('');
  const [linkErr, setLinkErr] = useState('');

  useEffect(() => {
    authAPI.config().then(({ data }) => setAuthConfig(data)).catch(() => undefined);
  }, []);

  // A sign-in that already has its own account: offered for joining into this one
  const [mergeOffer, setMergeOffer] = useState<
    { what: string; other: OtherAccount; join: () => Promise<{ data: LinkResult }> } | null
  >(null);
  const [joining, setJoining] = useState(false);

  const linked = async (send: (merge: boolean) => Promise<{ data: LinkResult }>, what: string) => {
    setLinkErr('');
    setLinkMsg('');
    try {
      const { data } = await send(false);
      startSession(data.user);
      setLinkMsg(`${what} added. You can now sign in with it.`);
    } catch (err: any) {
      const body = err?.response?.data;
      if (body?.canMerge && body.other) {
        setMergeOffer({ what, other: body.other, join: () => send(true) });
        return;
      }
      setLinkErr(body?.error || `Could not add ${what.toLowerCase()}`);
      throw err;
    }
  };

  const joinAccounts = async () => {
    if (!mergeOffer) return;
    setJoining(true);
    setLinkErr('');
    try {
      const { data } = await mergeOffer.join();
      startSession(data.user);
      setMergeOffer(null);
      setLinkMsg(`Accounts joined. Google and your mobile number now both open this account.` +
        (data.note ? ` ${data.note}` : ''));
      // the tree may have changed (two profiles of you became one): load it afresh
      setTimeout(() => window.location.reload(), data.note ? 6000 : 2500);
    } catch (err: any) {
      setLinkErr(err?.response?.data?.error || 'Could not join the accounts');
    } finally {
      setJoining(false);
    }
  };
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [userPerson, setUserPerson] = useState<Person | null>(null);

  const [formData, setFormData] = useState({
    firstName: '',
    lastName: '',
    birthday: '',
    location: '',
    gender: '',
    bio: '',
    ...detailsOf({}),
  });

  useEffect(() => {
    const fetchUserPerson = async () => {
      if (!user) return;

      try {
        const response = await personAPI.getAll();
        const person = response.data.find((p) => p.claimedBy === user.id);

        if (person) {
          setUserPerson(person);
          setFormData({
            firstName: person.firstName || '',
            lastName: person.lastName || '',
            birthday: person.birthday || '',
            location: person.location || '',
            gender: person.gender || '',
            bio: person.bio || '',
            ...detailsOf(person),
          });
        }
      } catch (err) {
        console.error('Failed to fetch user person:', err);
        setError('Failed to load profile data');
      } finally {
        setLoading(false);
      }
    };

    fetchUserPerson();
  }, [user]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!userPerson) {
      setError('No person profile found');
      return;
    }

    if (formData.deathDate.trim() && !DEATH_DATE.test(formData.deathDate.trim())) {
      setError('Date of death must look like 1950, 1950-04 or 1950-04-21');
      return;
    }

    setSaving(true);
    setError('');
    setSuccess('');

    try {
      await personAPI.update(userPerson.id, {
        firstName: formData.firstName,
        lastName: formData.lastName,
        birthday: formData.birthday,
        location: formData.location,
        gender: (formData.gender || undefined) as Person['gender'],
        bio: formData.bio,
        ...Object.fromEntries(DETAIL_FIELDS.map((f) => [f.key, formData[f.key].trim()])),
      });

      setSuccess('Profile updated successfully!');
      setTimeout(() => {
        onProfileUpdated();
        onClose();
      }, 1500);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to update profile');
    } finally {
      setSaving(false);
    }
  };

  const handlePhotoUpdated = (photoUrl: string) => {
    if (userPerson) {
      setUserPerson({ ...userPerson, photoUrl });
    }
  };

  if (loading) {
    return (
      <div className="edit-profile-overlay">
        <div className="edit-profile-modal">
          <div className="edit-profile-content">
            <p>Loading profile...</p>
          </div>
        </div>
      </div>
    );
  }

  if (!userPerson) {
    return (
      <div className="edit-profile-overlay" onClick={onClose}>
        <div className="edit-profile-modal" onClick={(e) => e.stopPropagation()}>
          <div className="edit-profile-header">
            <h2>Edit Profile</h2>
            <button className="modal-close" onClick={onClose}>
              ×
            </button>
          </div>
          <div className="edit-profile-content">
            <div className="profile-error">
              No person profile found. Please claim a node first.
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="edit-profile-overlay" onClick={onClose}>
      <div className="edit-profile-modal" onClick={(e) => e.stopPropagation()}>
        <div className="edit-profile-header">
          <h2>Edit Profile</h2>
          <button className="modal-close" onClick={onClose}>
            ×
          </button>
        </div>

        <div className="edit-profile-content">
          <form onSubmit={handleSubmit}>
            <div className="profile-section">
              <h3>Profile Photo</h3>
              <div className="current-photo-display">
                <div className="current-photo-avatar">
                  {userPerson.photoUrl ? (
                    <img src={userPerson.photoUrl} alt="Profile" />
                  ) : (
                    <div className="current-photo-placeholder">
                      {formData.firstName[0]}
                      {formData.lastName[0]}
                    </div>
                  )}
                </div>
                <div className="current-photo-info">
                  <p>Update your profile photo</p>
                  <PhotoUpload person={userPerson} onPhotoUpdated={handlePhotoUpdated} />
                </div>
              </div>
            </div>

            <div className="profile-section">
              <h3>Personal Information</h3>

              <div className="form-row">
                <div className="form-group">
                  <label htmlFor="firstName">First Name *</label>
                  <input
                    type="text"
                    id="firstName"
                    name="firstName"
                    value={formData.firstName}
                    onChange={handleChange}
                    required
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="lastName">Last Name *</label>
                  <input
                    type="text"
                    id="lastName"
                    name="lastName"
                    value={formData.lastName}
                    onChange={handleChange}
                    required
                  />
                </div>
              </div>

              <div className="form-row">
                <div className="form-group">
                  <label htmlFor="birthday">Birthday</label>
                  <input
                    type="date"
                    id="birthday"
                    name="birthday"
                    value={formData.birthday}
                    onChange={handleChange}
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="gender">Gender</label>
                  <select
                    id="gender"
                    name="gender"
                    value={formData.gender}
                    onChange={handleChange}
                  >
                    <option value="">Select Gender</option>
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                    <option value="Prefer not to say">Prefer not to say</option>
                  </select>
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="location">Location</label>
                <input
                  type="text"
                  id="location"
                  name="location"
                  value={formData.location}
                  onChange={handleChange}
                  placeholder="City, Country"
                />
              </div>

              <div className="form-group">
                <label htmlFor="bio">Bio</label>
                <textarea
                  id="bio"
                  name="bio"
                  value={formData.bio}
                  onChange={handleChange}
                  placeholder="Tell us about yourself..."
                />
              </div>
            </div>

            <div className="profile-section">
              <h3>Family Details</h3>
              <p className="profile-hint">All optional.</p>
              {DETAIL_FIELDS.map((f) => (
                <div className="form-group" key={f.key}>
                  <label htmlFor={f.key}>{f.label}</label>
                  <input
                    type="text"
                    id={f.key}
                    name={f.key}
                    value={formData[f.key]}
                    onChange={handleChange}
                    placeholder={f.placeholder}
                    maxLength={200}
                  />
                </div>
              ))}
            </div>

            {error && <div className="profile-error">{error}</div>}
            {success && <div className="profile-success">{success}</div>}

            <div className="form-actions">
              <button type="button" onClick={onClose} className="btn-cancel">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="btn-save">
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>

            <div className="profile-section">
              <h3>Ways to Sign In</h3>
              <p className="profile-hint">Add both, and either one opens this same account.</p>
              <div className="form-group">
                <label>Google</label>
                {user?.email ? (
                  <p className="signin-way">✓ {user.email}</p>
                ) : authConfig?.googleClientId ? (
                  <GoogleSignIn
                    clientId={authConfig.googleClientId}
                    text="signin_with"
                    onError={setLinkErr}
                    onCredential={(cred) => linked((merge) => authAPI.linkGoogle(cred, merge), 'Google')}
                  />
                ) : (
                  <p className="profile-hint">Not available on this server.</p>
                )}
              </div>
              <div className="form-group">
                <label>Mobile number</label>
                {user?.phone && user.phoneVerified ? (
                  <p className="signin-way">✓ {user.phone}</p>
                ) : authConfig?.firebase ? (
                  <PhoneSignIn
                    config={authConfig.firebase}
                    submitLabel="Add this number"
                    onToken={(t) => linked((merge) => authAPI.linkPhone(t, merge), 'Mobile number')}
                  />
                ) : (
                  <p className="profile-hint">Not available on this server.</p>
                )}
              </div>
              {mergeOffer && (
                <div className="merge-offer">
                  <p>
                    <strong>This {mergeOffer.what === 'Google' ? 'Google account' : 'mobile number'} already
                    has its own FamilyTree account</strong>
                    {mergeOffer.other.name ? `: ${mergeOffer.other.name}` : ''}
                    {mergeOffer.other.profile ? `, profile ${mergeOffer.other.profile}` : ''}
                    {mergeOffer.other.peopleAdded ? `, ${mergeOffer.other.peopleAdded} people added` : ''}.
                  </p>
                  <p>
                    If both accounts are yours, join them into one. Everything from the other account
                    moves here (the people it added, its conversation and pictures), your two profiles
                    become one, and either way of signing in opens this account. This can't be undone.
                  </p>
                  <div className="merge-actions">
                    <button type="button" className="btn-save" disabled={joining} onClick={joinAccounts}>
                      {joining ? 'Joining...' : 'Join the accounts'}
                    </button>
                    <button type="button" className="btn-cancel" disabled={joining} onClick={() => setMergeOffer(null)}>
                      Cancel
                    </button>
                  </div>
                </div>
              )}
              {linkMsg && <div className="profile-success">{linkMsg}</div>}
              {linkErr && <div className="profile-error">{linkErr}</div>}
            </div>
        </div>
      </div>
    </div>
  );
};

export default EditProfile;
