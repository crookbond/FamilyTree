import React from 'react';
import { Verification } from '../types/Person';

const LABELS: Record<Verification, { text: string; title: string }> = {
  confirmed: { text: '✓ Confirmed', title: 'Everyone on this link agrees, or it has enough evidence' },
  pending: { text: '… Pending', title: 'Waiting for someone on this link to confirm it' },
  unverified: { text: '? Unverified', title: 'Needs a cited source or two relatives descended from this person to vouch' },
  competing: { text: '⇄ Competing', title: 'Another parent was proposed for this place' },
  disputed: { text: '✕ Rejected', title: 'Someone on this link said it is wrong' },
};

const VerificationBadge: React.FC<{ verification: Verification; compact?: boolean }> = ({ verification, compact }) => {
  const label = LABELS[verification] || LABELS.unverified;
  return (
    <span className={`verification-badge v-${verification}`} title={label.title}>
      {compact ? label.text.split(' ')[0] : label.text}
    </span>
  );
};

export default VerificationBadge;
