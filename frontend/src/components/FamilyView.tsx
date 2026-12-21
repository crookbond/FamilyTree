import React, { useState, useEffect, useRef } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Person } from '../types/Person';
import { personAPI } from '../services/api';
import PersonPictures from './PersonPictures';
import AddFamilyMember from './AddFamilyMember';
import './ReviewLinks.css';
import './FamilyView.css';

interface ImmediateFamily {
  user: Person | null;
  parents: Person[];
  children: Person[];
  siblings: Person[];
  grandparents: Person[];
  grandchildren: Person[];
  unclesAunts: Person[];
  spouses: { person: Person; status: 'current' | 'previous' }[];
  halfSiblings: Person[];
  stepParents: Person[];
  stepSiblings: Person[];
  stepChildren: Person[];
  cousins: Person[];
  niecesNephews: Person[];
  halfUncleIds: string[];
  byMarriageIds: string[];
}

const EMPTY_FAMILY: ImmediateFamily = {
  user: null,
  parents: [],
  children: [],
  siblings: [],
  grandparents: [],
  grandchildren: [],
  unclesAunts: [],
  spouses: [],
  halfSiblings: [],
  stepParents: [],
  stepSiblings: [],
  stepChildren: [],
  cousins: [],
  niecesNephews: [],
  halfUncleIds: [],
  byMarriageIds: [],
};

const isMale = (p: Person) => ['male', 'm'].includes((p.gender || '').toLowerCase());
const isFemale = (p: Person) => ['female', 'f'].includes((p.gender || '').toLowerCase());

interface FamilyViewProps {
  /** goes up when the family changed (here or on another device): refresh without the loading screen */
  version?: number;
}

const FamilyView: React.FC<FamilyViewProps> = ({ version = 0 }) => {
  const { user, logout } = useAuth();
  const [family, setFamily] = useState<ImmediateFamily>(EMPTY_FAMILY);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showAddMember, setShowAddMember] = useState(false);

  const [picturesFor, setPicturesFor] = useState<Person | null>(null);

  useEffect(() => {
    fetchImmediateFamily();
  }, [user]);

  const firstVersion = useRef(version);
  useEffect(() => {
    if (version !== firstVersion.current) fetchImmediateFamily(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  // quiet: refresh in the background without the loading screen (keeps an open panel alive)
  const fetchImmediateFamily = async (quiet = false) => {
    if (!user) return;

    if (!quiet) setLoading(true);
    setError('');

    try {
      // Everyone is loaded once; relationship endpoints return ids we look up here
      const allPersonsResponse = await personAPI.getAll();
      const byId = new Map(allPersonsResponse.data.map((p) => [p.id, p]));
      const toPersons = (ids: (string | null | undefined)[]) =>
        Array.from(new Set(ids.filter((id): id is string => !!id)))
          .map((id) => byId.get(id))
          .filter((p): p is Person => !!p);

      const userPerson = allPersonsResponse.data.find((p) => p.claimedBy === user.id);
      if (!userPerson) {
        setError('No person node found for your account');
        setLoading(false);
        return;
      }

      const id = userPerson.id;
      const [
        parentsRes, childrenRes, siblingsRes, halfSiblingsRes, grandparentsRes, grandchildrenRes,
        unclesRes, spousesRes, stepParentsRes, stepSiblingsRes, stepChildrenRes, cousinsRes, niecesRes,
      ] = await Promise.all([
        personAPI.getParents(id),
        personAPI.getChildren(id),
        personAPI.getSiblings(id),
        personAPI.getHalfSiblings(id),
        personAPI.getAncestors(id, 1),
        personAPI.getDescendants(id, 1),
        personAPI.getUnclesAunts(id),
        personAPI.getSpouses(id),
        personAPI.getStepParents(id),
        personAPI.getStepSiblings(id),
        personAPI.getStepChildren(id),
        personAPI.getCousins(id),
        personAPI.getNiecesNephews(id),
      ]);

      setFamily({
        user: userPerson,
        parents: toPersons([parentsRes.data.parent1, parentsRes.data.parent2]),
        children: toPersons(childrenRes.data.children),
        siblings: toPersons(siblingsRes.data.siblings),
        halfSiblings: toPersons(halfSiblingsRes.data.halfSiblings),
        grandparents: toPersons(grandparentsRes.data.ancestors),
        grandchildren: toPersons(grandchildrenRes.data.descendants),
        unclesAunts: toPersons([...unclesRes.data.uncles, ...unclesRes.data.byMarriage]),
        halfUncleIds: unclesRes.data.halfUncles,
        byMarriageIds: unclesRes.data.byMarriage,
        spouses: spousesRes.data.spouses
          .map((sp) => ({ person: byId.get(sp.id), status: sp.status }))
          .filter((sp): sp is { person: Person; status: 'current' | 'previous' } => !!sp.person),
        stepParents: toPersons(stepParentsRes.data.stepParents),
        stepSiblings: toPersons(stepSiblingsRes.data.stepSiblings),
        stepChildren: toPersons(stepChildrenRes.data.stepChildren),
        cousins: toPersons(cousinsRes.data.cousins),
        niecesNephews: toPersons(niecesRes.data.niecesNephews),
      });
    } catch (err: any) {
      setError('Failed to load family data');
      console.error('Error fetching family:', err);
    } finally {
      setLoading(false);
    }
  };

  const renderPersonCard = (person: Person, relationship: string, hideBirthday: boolean = false) => (
    <button
      type="button"
      key={person.id}
      className="person-card"
      onClick={() => setPicturesFor(person)}
      aria-label={`Photo and links for ${person.firstName} ${person.lastName}`}
    >
      <div className="person-avatar">
        {person.photoUrl ? (
          <img src={person.photoUrl} alt={`${person.firstName} ${person.lastName}`} />
        ) : (
          <div className="avatar-placeholder">
            {person.firstName[0]}
            {person.lastName[0]}
          </div>
        )}
      </div>
      <h4>
        {person.firstName} {person.lastName}
      </h4>
      <p className="relationship-tag">{relationship}</p>
      {!hideBirthday && person.birthday && <p className="birth-info">{person.birthday}</p>}
      {/* Living people nobody has signed in as yet (link checks live on the Review links page) */}
      {!person.claimedBy && !person.deceased && (
        <span className="unclaimed-badge" title="Nobody has signed in as this person yet">
          Unclaimed
        </span>
      )}
    </button>
  );

  if (loading) {
    return (
      <div className="family-view">
        <div className="loading">Loading your family connections...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="family-view">
        <div className="error">{error}</div>
        <button onClick={logout} className="btn-logout">
          Logout
        </button>
      </div>
    );
  }

  return (
    <div className="family-view">
      {picturesFor && (
        <PersonPictures
          personId={picturesFor.id}
          name={`${picturesFor.firstName} ${picturesFor.lastName}`.trim()}
          onClose={() => setPicturesFor(null)}
          onChanged={() => fetchImmediateFamily(true)}
        />
      )}
      {/* Title, greeting and logout live in the dashboard bar above */}
      <div className="family-actions">
        <button onClick={() => setShowAddMember(true)} className="btn-add-member">
          + Add Family Member
        </button>
      </div>

      {family.user && (
        <div className="section user-section">
          <h2>You</h2>
          <div className="person-cards">
            {renderPersonCard(family.user, 'Me', true)}
          </div>
          <button type="button" className="btn-upload-photo" onClick={() => setPicturesFor(family.user!)}>
            Photo &amp; links
          </button>
        </div>
      )}

      {family.spouses.length > 0 && (
        <div className="section">
          <h2>Spouses</h2>
          <div className="person-cards">
            {family.spouses.map(({ person, status }) =>
              renderPersonCard(person, status === 'previous' ? 'Former spouse' : 'Spouse')
            )}
          </div>
        </div>
      )}

      {family.parents.length > 0 && (
        <div className="section">
          <h2>Parents</h2>
          <div className="person-cards">
            {family.parents.map((p) => renderPersonCard(p, 'Parent'))}
          </div>
        </div>
      )}

      {family.children.length > 0 && (
        <div className="section">
          <h2>Children</h2>
          <div className="person-cards">
            {family.children.map((p) => renderPersonCard(p, 'Child'))}
          </div>
        </div>
      )}

      {family.siblings.length > 0 && (
        <div className="section">
          <h2>Siblings</h2>
          <div className="person-cards">
            {family.siblings.map((p) => renderPersonCard(p, 'Sibling'))}
          </div>
        </div>
      )}

      {family.halfSiblings.length > 0 && (
        <div className="section">
          <h2>Half-siblings</h2>
          <div className="person-cards">
            {family.halfSiblings.map((p) => renderPersonCard(p, 'Half-sibling'))}
          </div>
        </div>
      )}

      {family.stepParents.length > 0 && (
        <div className="section">
          <h2>Step-parents</h2>
          <div className="person-cards">
            {family.stepParents.map((p) => renderPersonCard(p, 'Step-parent'))}
          </div>
        </div>
      )}

      {family.stepSiblings.length > 0 && (
        <div className="section">
          <h2>Step-siblings</h2>
          <div className="person-cards">
            {family.stepSiblings.map((p) => renderPersonCard(p, 'Step-sibling'))}
          </div>
        </div>
      )}

      {family.stepChildren.length > 0 && (
        <div className="section">
          <h2>Step-children</h2>
          <div className="person-cards">
            {family.stepChildren.map((p) => renderPersonCard(p, 'Step-child'))}
          </div>
        </div>
      )}

      {family.grandparents.length > 0 && (
        <div className="section">
          <h2>Grandparents</h2>
          <div className="person-cards">
            {family.grandparents.map((p) => renderPersonCard(p, 'Grandparent'))}
          </div>
        </div>
      )}

      {family.unclesAunts.length > 0 && (
        <div className="section">
          <h2>Uncles & Aunts</h2>
          <div className="person-cards">
            {family.unclesAunts.map((p) => {
              const base = isMale(p) ? 'Uncle' : isFemale(p) ? 'Aunt' : 'Uncle/Aunt';
              const label = family.byMarriageIds.includes(p.id)
                ? `${base} by marriage`
                : family.halfUncleIds.includes(p.id)
                ? `Half-${base.toLowerCase()}`
                : base;
              return renderPersonCard(p, label);
            })}
          </div>
        </div>
      )}

      {family.cousins.length > 0 && (
        <div className="section">
          <h2>Cousins</h2>
          <div className="person-cards">
            {family.cousins.map((p) => renderPersonCard(p, 'Cousin'))}
          </div>
        </div>
      )}

      {family.niecesNephews.length > 0 && (
        <div className="section">
          <h2>Nieces & nephews</h2>
          <div className="person-cards">
            {family.niecesNephews.map((p) => renderPersonCard(p, isMale(p) ? 'Nephew' : isFemale(p) ? 'Niece' : 'Niece/Nephew'))}
          </div>
        </div>
      )}

      {family.grandchildren.length > 0 && (
        <div className="section">
          <h2>Grandchildren</h2>
          <div className="person-cards">
            {family.grandchildren.map((p) => renderPersonCard(p, 'Grandchild'))}
          </div>
        </div>
      )}

      {family.parents.length === 0 &&
        family.children.length === 0 &&
        family.spouses.length === 0 &&
        family.siblings.length === 0 &&
        family.halfSiblings.length === 0 &&
        family.grandparents.length === 0 &&
        family.unclesAunts.length === 0 &&
        family.grandchildren.length === 0 && (
          <div className="no-family">
            <p>No immediate family members found yet.</p>
            <p>Start building your family connections!</p>
            <button
              onClick={() => setShowAddMember(true)}
              className="btn-add-first-member"
            >
              + Add Your First Family Member
            </button>
          </div>
        )}

      {showAddMember && family.user && (
        <AddFamilyMember
          userPerson={family.user}
          onClose={() => setShowAddMember(false)}
          onMemberAdded={() => {
            setShowAddMember(false);
            fetchImmediateFamily();
          }}
        />
      )}
    </div>
  );
};

export default FamilyView;
