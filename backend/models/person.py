from typing import Optional, List, Dict, Any, Union
from dataclasses import dataclass, field
import json

@dataclass
class Person:
    """Person model representing a node in the family tree"""

    id: str
    first_name: str
    last_name: str
    location: str
    birthday: str
    parent_1: Optional[str] = None
    parent_2: Optional[str] = None
    spouse: List[Union[str, Dict[str, str]]] = field(default_factory=list)  # Can be string or {"id": str, "status": str}
    children: List[str] = field(default_factory=list)
    birth_date: Optional[str] = None
    death_date: Optional[str] = None
    deceased: bool = False
    birth_place: Optional[str] = None
    death_place: Optional[str] = None
    maiden_name: Optional[str] = None
    native_village: Optional[str] = None
    gotra: Optional[str] = None
    occupation: Optional[str] = None
    gender: Optional[str] = None
    photo_url: Optional[str] = None
    bio: Optional[str] = None
    claimed_by: Optional[str] = None  # User ID who claimed this node
    is_private: bool = False  # If True, node is hidden from search results
    misc: Dict[str, Any] = field(default_factory=dict)
    links: List[Dict[str, Any]] = field(default_factory=list)  # each link with its verification

    def to_dict(self):
        """Convert person to dictionary"""
        return {
            'id': self.id,
            'firstName': self.first_name,
            'lastName': self.last_name,
            'location': self.location,
            'birthday': self.birthday,
            'parent1': self.parent_1,
            'parent2': self.parent_2,
            'spouse': self.spouse,
            'children': self.children,
            'birthDate': self.birth_date,
            'deathDate': self.death_date,
            'deceased': self.deceased,
            'birthPlace': self.birth_place,
            'deathPlace': self.death_place,
            'maidenName': self.maiden_name,
            'nativeVillage': self.native_village,
            'gotra': self.gotra,
            'occupation': self.occupation,
            'gender': self.gender,
            'photoUrl': self.photo_url,
            'bio': self.bio,
            'claimedBy': self.claimed_by,
            'isPrivate': self.is_private,
            'misc': self.misc,
            'links': self.links
        }

    @staticmethod
    def from_dict(data: dict):
        """Create person from dictionary"""
        # Handle misc field - if it's a string, parse it as JSON
        misc_data = data.get('misc', {})
        if isinstance(misc_data, str):
            try:
                misc_data = json.loads(misc_data)
            except:
                misc_data = {}

        return Person(
            id=data.get('id', ''),
            first_name=data.get('firstName', ''),
            last_name=data.get('lastName', ''),
            location=data.get('location', ''),
            birthday=data.get('birthday', ''),
            parent_1=data.get('parent1'),
            parent_2=data.get('parent2'),
            spouse=data.get('spouse', []),
            children=data.get('children', []),
            birth_date=data.get('birthDate'),
            death_date=data.get('deathDate'),
            deceased=bool(data.get('deceased')),
            birth_place=data.get('birthPlace'),
            death_place=data.get('deathPlace'),
            maiden_name=data.get('maidenName'),
            native_village=data.get('nativeVillage'),
            gotra=data.get('gotra'),
            occupation=data.get('occupation'),
            gender=data.get('gender'),
            photo_url=data.get('photoUrl'),
            bio=data.get('bio'),
            claimed_by=data.get('claimedBy'),
            is_private=data.get('isPrivate', False),
            misc=misc_data
        )
