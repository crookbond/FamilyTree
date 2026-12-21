export interface SpouseInfo {
  id: string;
  status: 'current' | 'previous';
}

export interface Person {
  id: string;
  firstName: string;
  lastName: string;
  location: string;
  birthday: string;
  parent1?: string | null;
  parent2?: string | null;
  spouse?: (string | SpouseInfo)[];
  children?: string[];
  birthDate?: string;
  deathDate?: string;
  deceased?: boolean;
  birthPlace?: string;
  deathPlace?: string;
  maidenName?: string;
  nativeVillage?: string;
  gotra?: string;
  occupation?: string;
  gender?: 'Male' | 'Female' | 'male' | 'female' | 'other';
  photoUrl?: string;
  bio?: string;
  claimedBy?: string;
  misc?: Record<string, any>;
  links?: PersonLink[];
}

export interface User {
  id: string;
  email: string;
  phone?: string | null;
  phoneVerified?: boolean;
  firstName: string;
  lastName: string;
  birthday: string;
  createdAt?: string;
  token?: string; // signed sign-in token from login/registration
  requiresClaim?: boolean; // registration found a profile that may be theirs
}

export interface Relationship {
  id: string;
  type: 'parent' | 'child' | 'spouse' | 'sibling';
  fromPersonId: string;
  toPersonId: string;
  startDate?: string;
  endDate?: string;
}

export interface FamilyTreeNode {
  person: Person;
  parents: Person[];
  children: Person[];
  spouses: Person[];
  siblings: Person[];
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterData {
  email: string;
  password: string;
  firstName: string;
  lastName: string;
  birthday: string;
  phone?: string;
}

// ---- Link verification ----
export type Verification = 'confirmed' | 'pending' | 'unverified' | 'competing' | 'disputed';

/** A direct link as it appears on a person (parents, children, spouses). */
export interface PersonLink {
  id: string;
  kind: 'parent' | 'child' | 'spouse';
  personId: string;
  verification: Verification;
  vouches: number;
  cited: boolean;
  flagged: boolean;
  slot?: number;
  status?: 'current' | 'previous';
}

export interface PersonBrief {
  id: string;
  name: string;
  birthday: string;
  claimed: boolean;
}

export interface LinkEvent {
  at: string;
  by: 'you' | 'someone' | 'system';
  action: string;
  note?: string;
}

/** Full detail of one link, as the review and link endpoints return it. */
export interface LinkDetail {
  id: string;
  kind: 'parent' | 'spouse';
  state: 'active' | 'competing' | 'disputed';
  verification: Verification;
  support: Verification;
  from: PersonBrief;
  to: PersonBrief;
  slot?: number | null;
  status?: string | null;
  vouches: number;
  qualifyingVouches: number;
  flags: number;
  cited: boolean;
  citation?: string | null;
  source?: string | null;
  createdAt?: string | null;
  history: LinkEvent[];
  currentParent?: PersonBrief | null;
  youVouched: boolean;
  youFlagged: boolean;
  youRejected: boolean;
  onYourProfile: boolean;
  addedByYou: boolean;
}

export interface MergeSuggestion {
  keep: PersonBrief & { links: number; isYou: boolean };
  duplicate: PersonBrief & { links: number };
  reasons: string[];
}

export interface LinkReview {
  personId: string;
  toAnswer: LinkDetail[];
  competing: LinkDetail[];
  flagged: LinkDetail[];
  disputed: LinkDetail[];
  mergeSuggestions: MergeSuggestion[];
  summary: Record<Verification, number>;
  error?: string;
}
