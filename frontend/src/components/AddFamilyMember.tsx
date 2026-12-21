import React, { useState } from 'react';
import { Person, SpouseInfo } from '../types/Person';
import { personAPI } from '../services/api';
import './AddFamilyMember.css';

interface AddFamilyMemberProps {
  userPerson: Person;
  onClose: () => void;
  onMemberAdded: () => void;
}

type RelationType = 'parent' | 'child' | 'sibling' | 'spouse';
type SpouseStatus = 'current' | 'previous';

const AddFamilyMember: React.FC<AddFamilyMemberProps> = ({
  userPerson,
  onClose,
  onMemberAdded,
}) => {
  const [relationType, setRelationType] = useState<RelationType>('parent');
  const [formData, setFormData] = useState({
    firstName: '',
    lastName: '',
    birthday: '',
    gender: '',
    location: '',
    bio: '',
  });
  const [parentSlot, setParentSlot] = useState<1 | 2>(1);
  const [spouseStatus, setSpouseStatus] = useState<SpouseStatus>('current');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>
  ) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      // Create the new person
      const newPersonData = {
        firstName: formData.firstName,
        lastName: formData.lastName,
        birthday: formData.birthday,
        gender: formData.gender as 'Male' | 'Female' | 'male' | 'female' | 'other',
        location: formData.location,
        bio: formData.bio,
      };

      const newPersonResponse = await personAPI.create(newPersonData);
      const newPerson = newPersonResponse.data;

      // Establish the relationship based on type
      if (relationType === 'parent') {
        // Set this new person as parent of the user
        const updateData: Partial<Person> = {};
        if (parentSlot === 1) {
          updateData.parent1 = newPerson.id;
        } else {
          updateData.parent2 = newPerson.id;
        }
        await personAPI.update(userPerson.id, updateData);
      } else if (relationType === 'child') {
        // Set the user as parent of the new person
        const updateData: Partial<Person> = {};
        if (parentSlot === 1) {
          updateData.parent1 = userPerson.id;
        } else {
          updateData.parent2 = userPerson.id;
        }
        await personAPI.update(newPerson.id, updateData);
      } else if (relationType === 'sibling') {
        // Set the same parents for the new person as the user
        const updateData: Partial<Person> = {
          parent1: userPerson.parent1 || undefined,
          parent2: userPerson.parent2 || undefined,
        };
        await personAPI.update(newPerson.id, updateData);
      } else if (relationType === 'spouse') {
        // Add each person to the other's spouse array with status
        const userSpouses = userPerson.spouse || [];
        const newPersonSpouses = newPerson.spouse || [];

        // Helper function to check if spouse already exists
        const spouseExists = (spouses: (string | SpouseInfo)[], spouseId: string) => {
          return spouses.some(s =>
            typeof s === 'string' ? s === spouseId : s.id === spouseId
          );
        };

        // Create spouse info objects
        const newSpouseForUser: SpouseInfo = { id: newPerson.id, status: spouseStatus };
        const newSpouseForNewPerson: SpouseInfo = { id: userPerson.id, status: spouseStatus };

        // Add new person to user's spouse list
        if (!spouseExists(userSpouses, newPerson.id)) {
          await personAPI.update(userPerson.id, {
            spouse: [...userSpouses, newSpouseForUser]
          });
        }

        // Add user to new person's spouse list
        if (!spouseExists(newPersonSpouses, userPerson.id)) {
          await personAPI.update(newPerson.id, {
            spouse: [...newPersonSpouses, newSpouseForNewPerson]
          });
        }
      }

      onMemberAdded();
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to add family member');
      setLoading(false);
    }
  };

  return (
    <div className="add-family-overlay">
      <div className="add-family-modal">
        <div className="add-family-header">
          <h2>Add Family Member</h2>
          <button className="close-btn" onClick={onClose}>
            &times;
          </button>
        </div>

        <div className="add-family-content">
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="relationType">Relationship Type</label>
              <select
                id="relationType"
                name="relationType"
                value={relationType}
                onChange={(e) => setRelationType(e.target.value as RelationType)}
                required
              >
                <option value="parent">Parent</option>
                <option value="child">Child</option>
                <option value="sibling">Sibling</option>
                <option value="spouse">Spouse</option>
              </select>
            </div>

            {(relationType === 'parent' || relationType === 'child') && (
              <div className="form-group">
                <label htmlFor="parentSlot">
                  {relationType === 'parent' ? 'Parent Slot' : 'Which parent are you?'}
                </label>
                <select
                  id="parentSlot"
                  name="parentSlot"
                  value={parentSlot}
                  onChange={(e) => setParentSlot(Number(e.target.value) as 1 | 2)}
                  required
                >
                  <option value={1}>Father</option>
                  <option value={2}>Mother</option>
                </select>
                <small className="form-help">
                  {relationType === 'parent'
                    ? 'Choose which parent slot to fill (if both parents exist, this will replace the existing parent)'
                    : 'Choose which parent slot you occupy for this child'}
                </small>
              </div>
            )}

            {relationType === 'spouse' && (
              <div className="form-group">
                <label htmlFor="spouseStatus">Relationship Status</label>
                <select
                  id="spouseStatus"
                  name="spouseStatus"
                  value={spouseStatus}
                  onChange={(e) => setSpouseStatus(e.target.value as SpouseStatus)}
                  required
                >
                  <option value="current">Current Spouse</option>
                  <option value="previous">Previous Spouse</option>
                </select>
                <small className="form-help">
                  Select whether this is a current or previous spouse
                </small>
              </div>
            )}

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
                <label htmlFor="birthday">Birthday *</label>
                <input
                  type="date"
                  id="birthday"
                  name="birthday"
                  value={formData.birthday}
                  onChange={handleChange}
                  required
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
                  <option value="">Select...</option>
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                  <option value="other">Other</option>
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
                placeholder="City, State/Country"
              />
            </div>

            <div className="form-group">
              <label htmlFor="bio">Bio</label>
              <textarea
                id="bio"
                name="bio"
                value={formData.bio}
                onChange={handleChange}
                rows={3}
                placeholder="Optional biographical information..."
              />
            </div>

            {error && <div className="error-message">{error}</div>}

            <div className="form-actions">
              <button type="button" onClick={onClose} className="btn-cancel">
                Cancel
              </button>
              <button type="submit" className="btn-submit" disabled={loading}>
                {loading ? 'Adding...' : 'Add Family Member'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

export default AddFamilyMember;
