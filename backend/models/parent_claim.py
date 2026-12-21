from typing import Optional
from dataclasses import dataclass

@dataclass
class ParentClaim:
    """Parent-child relationship claim request model"""

    id: str
    requester_id: str  # Person ID making the request
    target_id: str  # Person ID being claimed
    parent_slot: int  # 1 or 2 (parent1 or parent2) - only used for parent claims
    claim_type: str  # 'child_to_parent' or 'parent_to_child'
    status: str  # 'pending', 'accepted', 'rejected'
    requester_user_id: str  # User ID who made the request
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None

    def to_dict(self):
        """Convert parent claim to dictionary"""
        return {
            'id': self.id,
            'requesterId': self.requester_id,
            'targetId': self.target_id,
            'parentSlot': self.parent_slot,
            'claimType': self.claim_type,
            'status': self.status,
            'requesterUserId': self.requester_user_id,
            'createdAt': self.created_at,
            'resolvedAt': self.resolved_at
        }

    @staticmethod
    def from_dict(data: dict):
        """Create parent claim from dictionary"""
        return ParentClaim(
            id=data.get('id', ''),
            requester_id=data.get('requesterId', ''),
            target_id=data.get('targetId', ''),
            parent_slot=data.get('parentSlot', 1),
            claim_type=data.get('claimType', 'child_to_parent'),
            status=data.get('status', 'pending'),
            requester_user_id=data.get('requesterUserId', ''),
            created_at=data.get('createdAt'),
            resolved_at=data.get('resolvedAt')
        )
