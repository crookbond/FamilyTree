// Optional details kept on a person. All may be left blank.
export type DetailKey = 'birthPlace' | 'deathDate' | 'deathPlace' | 'maidenName' | 'nativeVillage' | 'gotra' | 'occupation';

export const DETAIL_FIELDS: { key: DetailKey; label: string; placeholder: string }[] = [
  { key: 'birthPlace', label: 'Place of birth', placeholder: 'Town or village, district' },
  { key: 'deathDate', label: 'Date of death', placeholder: 'YYYY, YYYY-MM or YYYY-MM-DD' },
  { key: 'deathPlace', label: 'Place of death', placeholder: 'Town or village, district' },
  { key: 'maidenName', label: 'Maiden name', placeholder: 'Surname before marriage' },
  { key: 'nativeVillage', label: 'Native village', placeholder: 'Ancestral village' },
  { key: 'gotra', label: 'Gotra', placeholder: 'e.g. Kashyap' },
  { key: 'occupation', label: 'Occupation', placeholder: 'e.g. Teacher, farmer' },
];

export const DEATH_DATE = /^\d{4}(-\d{2}(-\d{2})?)?$/;

export type Details = Record<DetailKey, string>;

export const detailsOf = (p: Partial<Record<DetailKey, string | null | undefined>>): Details =>
  Object.fromEntries(DETAIL_FIELDS.map((f) => [f.key, p[f.key] || ''])) as Details;
