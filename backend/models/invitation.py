from dataclasses import dataclass
from typing import Optional
from datetime import datetime, timedelta
import uuid

@dataclass
class Invitation:
    """Invitation model for claiming person nodes"""

    id: str
    token: str  # Unique token for URL
    inviter_user_id: str
    target_person_id: str
    recipient_email: str
    status: str  # 'pending', 'accepted', 'expired', 'cancelled'
    created_at: str
    expires_at: str
    accepted_at: Optional[str] = None

    def to_dict(self):
        """Convert invitation to dictionary"""
        return {
            'id': self.id,
            'token': self.token,
            'inviterUserId': self.inviter_user_id,
            'targetPersonId': self.target_person_id,
            'recipientEmail': self.recipient_email,
            'status': self.status,
            'createdAt': self.created_at,
            'expiresAt': self.expires_at,
            'acceptedAt': self.accepted_at
        }

    @staticmethod
    def create_new(inviter_user_id: str, target_person_id: str, recipient_email: str):
        """Factory method to create new invitation"""
        now = datetime.utcnow()
        return Invitation(
            id=str(uuid.uuid4()),
            token=str(uuid.uuid4()),  # Unique token for URL
            inviter_user_id=inviter_user_id,
            target_person_id=target_person_id,
            recipient_email=recipient_email,
            status='pending',
            created_at=now.isoformat(),
            expires_at=(now + timedelta(days=7)).isoformat(),
            accepted_at=None
        )

    @staticmethod
    def from_dict(data: dict):
        """Create invitation from dictionary"""
        return Invitation(
            id=data.get('id', ''),
            token=data.get('token', ''),
            inviter_user_id=data.get('inviterUserId', ''),
            target_person_id=data.get('targetPersonId', ''),
            recipient_email=data.get('recipientEmail', ''),
            status=data.get('status', 'pending'),
            created_at=data.get('createdAt', ''),
            expires_at=data.get('expiresAt', ''),
            accepted_at=data.get('acceptedAt')
        )

    def is_expired(self) -> bool:
        """Check if invitation has expired"""
        if self.status != 'pending':
            return True
        try:
            expires = datetime.fromisoformat(self.expires_at)
            return datetime.utcnow() > expires
        except:
            return True
