from typing import Optional
from dataclasses import dataclass

@dataclass
class Relationship:
    """Relationship model representing an edge in the family tree"""

    id: str
    type: str  # parent, child, spouse, sibling
    from_person_id: str
    to_person_id: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    state: Optional[str] = None  # linked | existing | competing

    def to_dict(self):
        """Convert relationship to dictionary"""
        return {
            'id': self.id,
            'type': self.type,
            'fromPersonId': self.from_person_id,
            'toPersonId': self.to_person_id,
            'startDate': self.start_date,
            'endDate': self.end_date,
            'state': self.state
        }

    @staticmethod
    def from_dict(data: dict):
        """Create relationship from dictionary"""
        return Relationship(
            id=data.get('id', ''),
            type=data.get('type', ''),
            from_person_id=data.get('fromPersonId', ''),
            to_person_id=data.get('toPersonId', ''),
            start_date=data.get('startDate'),
            end_date=data.get('endDate')
        )
