import axios from 'axios';
import { addBase, appPath, removeBase } from '../basePath';
import { Person, Relationship, User, LoginCredentials, RegisterData, LinkDetail, LinkReview, MergeSuggestion } from '../types/Person';

// Relative, so it works from localhost, the LAN, and under a path such as /familytree
const API_BASE_URL = import.meta.env.VITE_API_URL || appPath('/api');

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor: send the sign-in token (userId is still added for older routes, but the server ignores it as proof)
api.interceptors.request.use((config) => {
  config.data = removeBase(config.data);
  const userStr = localStorage.getItem('user');
  if (userStr) {
    try {
      const user = JSON.parse(userStr);

      // The signed token from login is what proves who you are
      if (user.token) {
        config.headers = config.headers || {};
        config.headers.Authorization = `Bearer ${user.token}`;
      }

      // Add userId to request
      if (config.method === 'get' || config.method === 'delete') {
        // For GET/DELETE requests, add to query params
        config.params = { ...config.params, userId: user.id };
      } else {
        // For POST/PUT/PATCH requests, add to request body
        if (config.data) {
          config.data = { ...config.data, userId: user.id };
        } else {
          config.data = { userId: user.id };
        }
      }
    } catch (error) {
      console.error('Failed to parse user from localStorage:', error);
    }
  }
  return config;
}, (error) => {
  return Promise.reject(error);
});

// Response interceptor: Handle 401 responses
api.interceptors.response.use(
  (response) => {
    response.data = addBase(response.data);
    return response;
  },
  (error) => {
    const url = error.config?.url || '';
    // A refused sign-in (password, Google or phone) shows its message; it isn't an expired session
    const isSignInAttempt = url.includes('/auth/login') || url.includes('/auth/register') || url.includes('/auth/google') || url.includes('/auth/phone');
    if (error.response?.status === 401 && !isSignInAttempt) {
      // Clear invalid user and redirect to login
      localStorage.removeItem('user');
      window.location.href = appPath('/');
    }
    return Promise.reject(error);
  }
);

// Which sign-in methods the server offers. Password sign-in is only on test servers.
export interface FirebaseWebConfig {
  apiKey: string;
  projectId: string;
  authDomain: string;
  appId?: string | null;
}

export interface AuthConfig {
  googleClientId: string | null;
  firebase: FirebaseWebConfig | null;
  passwordLogin: boolean;
}

export type PhoneSignInResult =
  | { needName: true; phone: string }
  | { success: boolean; created: boolean; user: User; needName?: undefined };

export interface LinkResult {
  success: boolean;
  merged?: boolean;
  note?: string | null;
  user: User;
}

// The other account, when a sign-in being added already has one (409 with canMerge)
export interface OtherAccount {
  name: string;
  signIn: string;
  profile: string | null;
  peopleAdded: number;
}

export const authAPI = {
  login: (credentials: LoginCredentials) =>
    api.post<{ success: boolean; user: User }>('/auth/login', credentials),
  register: (data: RegisterData) =>
    api.post<User>('/auth/register', data),
  config: () => api.get<AuthConfig>('/auth/config'),
  google: (credential: string) =>
    api.post<{ success: boolean; created: boolean; user: User }>('/auth/google', { credential }),
  phone: (idToken: string, firstName?: string, lastName?: string) =>
    api.post<PhoneSignInResult>('/auth/phone', { idToken, firstName, lastName }),
  // merge: true joins the other sign-in's own account into this one (after the person agreed)
  linkPhone: (idToken: string, merge = false) =>
    api.post<LinkResult>('/auth/phone/link', { idToken, merge }),
  linkGoogle: (credential: string, merge = false) =>
    api.post<LinkResult>('/auth/google/link', { credential, merge }),
};

// Looking after a profile: who may edit, the steward, disputes, history (backend/services/stewardship.py)
export interface CareChange {
  field: string;
  from: unknown;
  to: unknown;
}
export interface CareEdit {
  id: string;
  at: string;
  byName: string;
  changes: CareChange[];
  undoes?: string | null;
  canUndo: boolean;
}
export interface CareDispute {
  id: string;
  field: string;
  value: string;
  current: string | null;
  note: string;
  byName: string;
  at: string;
  mine: boolean;
  canResolve: boolean;
  needsAdmin: boolean;
}
export interface CareRelative {
  userId: string;
  name: string;
  relation: string;
}
export interface Care {
  applies: boolean;
  canEdit: boolean;
  isAdmin: boolean;
  me: { relation: string; rank: number } | null;
  steward: CareRelative | null;
  isSteward: boolean;
  canTakeOver: boolean;
  canHandOver: boolean;
  relatives: CareRelative[];
  canDispute: boolean;
  disputes: CareDispute[];
  history: CareEdit[];
}

export const careAPI = {
  get: (id: string) => api.get<Care>(`/persons/${id}/care`),
  takeOver: (id: string) => api.post<Care>(`/persons/${id}/steward`, { action: 'take' }),
  handOver: (id: string, toUserId: string) => api.post<Care>(`/persons/${id}/steward`, { action: 'handover', toUserId }),
  dispute: (id: string, field: string, value: string, note: string) =>
    api.post<Care>(`/persons/${id}/disputes`, { field, value, note }),
  settle: (id: string, disputeId: string, decision: 'accept' | 'keep' | 'withdraw') =>
    api.post<Care>(`/persons/${id}/disputes/${disputeId}`, { decision }),
  undo: (id: string, editId: string) => api.post<Care>(`/persons/${id}/history/${editId}/undo`),
};

export const personAPI = {
  getAll: () => api.get<Person[]>('/persons'),
  getById: (id: string) => api.get<Person>(`/persons/${id}`),
  create: (person: Omit<Person, 'id'>) => api.post<Person>('/persons', person),
  update: (id: string, person: Partial<Person>) => api.put<Person>(`/persons/${id}`, person),
  delete: (id: string) => api.delete(`/persons/${id}`),
  getParents: (id: string) => api.get<{ parent1: string | null; parent2: string | null }>(`/persons/${id}/parents`),
  getChildren: (id: string) => api.get<{ children: string[] }>(`/persons/${id}/children`),
  getSiblings: (id: string) => api.get<{ siblings: string[] }>(`/persons/${id}/siblings`),
  getStepSiblings: (id: string) => api.get<{ stepSiblings: string[] }>(`/persons/${id}/step-siblings`),
  getAncestors: (id: string, depth: number) => api.get<{ ancestors: string[]; depth: number }>(`/persons/${id}/ancestors?depth=${depth}`),
  getUnclesAunts: (id: string, relationship?: number) =>
    api.get<{ uncles: string[]; halfUncles: string[]; byMarriage: string[] }>(`/persons/${id}/uncles${relationship !== undefined ? `?relationship=${relationship}` : ''}`),
  getStepParents: (id: string) => api.get<{ stepParents: string[] }>(`/persons/${id}/step-parents`),
  getHalfSiblings: (id: string) => api.get<{ halfSiblings: string[] }>(`/persons/${id}/half-siblings`),
  getSpouses: (id: string) => api.get<{ spouses: { id: string; status: 'current' | 'previous' }[] }>(`/persons/${id}/spouses`),
  getStepChildren: (id: string) => api.get<{ stepChildren: string[] }>(`/persons/${id}/step-children`),
  getCousins: (id: string) => api.get<{ cousins: string[] }>(`/persons/${id}/cousins`),
  getNiecesNephews: (id: string) => api.get<{ niecesNephews: string[] }>(`/persons/${id}/nieces-nephews`),
  getDescendants: (id: string, depth: number) => api.get<{ descendants: string[]; depth: number }>(`/persons/${id}/descendants?depth=${depth}`),
  collapseTree: (id: string) => api.post<{ message: string; merged: number; details: any[] }>(`/collapse-tree/${id}`),
};

export const relationshipAPI = {
  getAll: () => api.get<Relationship[]>('/relationships'),
  getByPersonId: (personId: string) => api.get<Relationship[]>(`/relationships/person/${personId}`),
  create: (relationship: Omit<Relationship, 'id'>) => api.post<Relationship>('/relationships', relationship),
  delete: (id: string) => api.delete(`/relationships/${id}`),
};

/**
 * Invites: the only way to become someone already in the tree. A relative makes a link for one
 * person and sends it; whoever opens it, signs in and says "this is me" becomes that person
 * (rules: backend/services/invites.py).
 */
export interface InviteLink {
  token: string;
  personId: string;
  expiresAt: number; // seconds since 1970
}

export interface InviteInfo {
  personId: string;
  personName: string;
  invitedBy: string;
  expiresAt: number;
  /** signed in only: take the profile, or join your own profile into it */
  mode?: 'claim' | 'merge';
  yourProfile?: { id: string; name: string; links: number };
}

export const inviteAPI = {
  check: (personId: string) => api.get<{ canInvite: boolean; whyNot: string | null }>(`/persons/${personId}/invite`),
  create: (personId: string) => api.post<InviteLink>(`/persons/${personId}/invite`, {}),
  info: (token: string) => api.get<InviteInfo>(`/invites/${token}`),
  accept: (token: string) =>
    api.post<{ success: boolean; personId: string; merged: boolean; skippedLinks?: string[] }>(`/invites/${token}/accept`, {}),
  cancel: (token: string) => api.delete(`/invites/${token}`),
  /** an account with no profile starts its own tree */
  startTree: (fields: { firstName: string; lastName: string; gender?: string }) => api.post<Person>('/me/start', fields),
};

// "Is this you?": a relative recorded your phone number or email on a profile
export interface ContactQuestion {
  id: string;
  via: 'phone' | 'email';
  personName: string;
  addedBy: string;
  willMerge: boolean; // you already have a profile, which would be joined into this one
}
export interface ContactNote {
  id: string;
  via: 'phone' | 'email';
  personName: string;
}
export const contactMatchAPI = {
  list: () => api.get<{ questions: ContactQuestion[]; notes: ContactNote[] }>('/contact-matches'),
  answer: (id: string, yes: boolean) =>
    api.post<{ success: boolean; personId?: string; merged?: boolean; declined?: boolean }>(`/contact-matches/${id}`, { yes }),
  seen: (id: string) => api.post(`/contact-matches/${id}/seen`, {}),
};

// Link verification: confirm, reject, cite and resolve family links
export const linkAPI = {
  review: () => api.get<LinkReview>('/links/review'),
  get: (id: string) => api.get<LinkDetail>(`/links/${id}`),
  confirm: (id: string) => api.post<LinkDetail>(`/links/${id}/confirm`, {}),
  reject: (id: string, note?: string) => api.post<LinkDetail>(`/links/${id}/reject`, { note }),
  restore: (id: string) => api.post<LinkDetail>(`/links/${id}/restore`, {}),
  cite: (id: string, citation: string) => api.post<LinkDetail>(`/links/${id}/cite`, { citation }),
  resolve: (id: string, keep: 'proposed' | 'current') =>
    api.post<LinkDetail>(`/links/${id}/resolve`, { keep }),
};

// Possible duplicate people: suggested, merged only when approved
export const mergeAPI = {
  suggestions: (personId: string) => api.get<MergeSuggestion[]>(`/persons/${personId}/merge-suggestions`),
  approve: (keepId: string, duplicateId: string) =>
    api.post<{ success: boolean; linksMoved: number; skippedLinks?: string[] }>('/merges', { keepId, duplicateId }),
  dismiss: (keepId: string, duplicateId: string) =>
    api.post<{ success: boolean }>('/merges/dismiss', { keepId, duplicateId }),
};

// A whole family tree in one request
export interface TreePerson {
  id: string;
  generation: number;
  firstName: string;
  lastName: string;
  gender?: string | null;
  birthday?: string | null;
  deathDate?: string | null;
  deceased?: boolean;
  photoUrl?: string | null;
  photoKind?: PhotoKind;
  isMe: boolean;
  claimed: boolean;
  private: boolean;
}

export interface FamilyTree {
  rootId: string;
  up: number;
  down: number;
  truncatedBelow: number | null;
  moreAbove: boolean;
  wide?: boolean;
  limit?: number;
  people: TreePerson[];
  parentLinks: { parent: string; child: string; verification: string }[];
  spouseLinks: { a: string; b: string; status: string; verification: string }[];
}

/** A number that changes whenever anyone changes the family: open pages redraw when it does. */
export const changesAPI = {
  version: () => api.get<{ version: string }>('/changes'),
};

export const treeAPI = {
  // personId 'me' = your own profile; down 'all' = every generation below
  get: (personId: string, up: number, down: number | 'all', opts: { wide?: boolean; limit?: number } = {}) =>
    api.get<FamilyTree>(`/persons/${personId}/tree`, {
      params: { up, down, wide: opts.wide ? 1 : 0, ...(opts.limit ? { limit: opts.limit } : {}) },
    }),
};

// Family assistant: questions and additions typed as sentences, any language
export interface AssistantResult {
  id: string;
  name: string;
  term: string;
  detail?: string | null;
  code?: string;
  birthday?: string | null;
}

export interface PreviewPerson {
  id: string;
  name: string;
  gender?: string | null;
  status: 'new' | 'kept' | 'deleted' | 'alone' | 'changed';
  you?: boolean;
}

export interface PreviewLink {
  from: string;
  to: string;
  kind: 'parent' | 'spouse';
  status: 'new' | 'corrected' | 'removed' | 'kept';
}

/** What a plan waiting for "yes" would do, for drawing. */
export interface PlanPreview {
  people: PreviewPerson[];
  links: PreviewLink[];
}

export interface AssistantReply {
  reply: string;
  language?: string;
  results: AssistantResult[];
  pending: { id: string; summary: string; preview?: PlanPreview | null } | null;
  changed?: boolean;
  parser?: string;
  ms?: number;
  error?: string;
}

export const assistantAPI = {
  ask: (message: string, history: { role: string; text: string }[]) =>
    api.post<AssistantReply>('/assistant', { message, history }),
  confirm: (planId?: string) => api.post<AssistantReply>('/assistant/confirm', { planId }),
  cancel: () => api.post<AssistantReply>('/assistant/cancel', {}),
  history: () => api.get<AssistantHistory>('/assistant/history'),
  clearHistory: () => api.delete<{ removed: number }>('/assistant/history'),
};

/** One saved message of the conversation with the assistant (seconds since 1970 in `at`). */
export interface SavedAssistantMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  at: number;
  changed?: boolean;
  pendingId?: string | null;
  results?: AssistantResult[];
  preview?: PlanPreview | null;
}

export interface AssistantHistory {
  messages: SavedAssistantMessage[];
  /** The plan still waiting for "yes", if any: only its message keeps its buttons. */
  pendingId: string | null;
}

// Pictures and profile links (rules: backend/services/photos.py)
export type PhotoKind = 'real' | 'ai' | 'mine' | 'mine-ai' | null;
export type Visibility = 'everyone' | 'me';

export interface ProfileLink {
  label: string;
  url: string;
}

export interface Pictures {
  personId: string;
  photoUrl: string | null; // what you see: your own picture, else the photo, else the AI one
  photoKind: PhotoKind;
  realPhotoUrl: string | null;
  aiPhoto: { url: string; byName: string; mine: boolean; at?: string; model?: string } | null;
  myPhoto: { url: string; ai: boolean } | null;
  profileLinks: ProfileLink[];
  canEdit: boolean;
  whyNot: string | null;
  canReplaceAi: boolean;
  imageModel: string;
  imageModelNote: string | null;
}

export interface PhotoSource {
  id: string;
  name: string;
  photoUrl: string;
  relation: string;
  blood: boolean;
  distance: number;
  birthYear: number | null;
}

export interface AiDraft {
  draftId: string;
  url: string;
  seed: number;
}

export interface AiResult {
  drafts: AiDraft[];
  prompt: string; // exactly what the image model is told
  model: string;
  note: string | null;
  canShare: boolean;
}

export interface AiOptions {
  models: { name: string; label: string; note: string | null; available: boolean; default: boolean }[];
  styles: string[];
  expressions: string[];
  features: string[];
  defaultAge: number;
  birthYear: number | null;
  deathYear: number | null;
  sex: 'M' | 'F' | null;
  maxSources: number;
  maxCount: number;
}

export interface AiRequest {
  sources: { id: string; weight: number }[]; // weight 0-100: how much the result looks like them
  age?: number;
  style?: string;
  expression?: string;
  features?: string[];
  note?: string;
  model?: string;
  count?: number; // variations, 1-4
  seed?: number; // keep one variation's framing
}

export const picturesAPI = {
  get: (personId: string) => api.get<Pictures>(`/persons/${personId}/pictures`),
  upload: (personId: string, file: File, visibility: Visibility) => {
    const form = new FormData();
    form.append('file', file);
    form.append('visibility', visibility);
    return api.post<Pictures>(`/persons/${personId}/photo`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  remove: (personId: string, visibility: Visibility) =>
    api.delete<Pictures>(`/persons/${personId}/photo`, { params: { visibility } }),
  setLinks: (personId: string, links: ProfileLink[]) =>
    api.put<Pictures>(`/persons/${personId}/profile-links`, { links }),
  sources: (personId: string) => api.get<PhotoSource[]>(`/persons/${personId}/ai-photo/sources`),
  aiOptions: (personId: string) => api.get<AiOptions>(`/persons/${personId}/ai-photo/options`),
  generate: (personId: string, body: AiRequest) =>
    api.post<AiResult>(`/persons/${personId}/ai-photo/generate`, body),
  saveAi: (personId: string, draftId: string, visibility: Visibility) =>
    api.post<Pictures>(`/persons/${personId}/ai-photo`, { draftId, visibility }),
  deleteAi: (personId: string) => api.delete<Pictures>(`/persons/${personId}/ai-photo`),
};

export default api;
