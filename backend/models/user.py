from typing import Optional
from dataclasses import dataclass
import bcrypt
import hashlib

@dataclass
class User:
    """User model for authentication and node claiming"""

    id: str
    email: str
    password_hash: str
    first_name: str
    last_name: str
    birthday: str
    phone: Optional[str] = None
    phone_verified: bool = False
    email_verified: bool = True
    created_at: Optional[str] = None

    def to_dict(self):
        """Convert user to dictionary (excluding password_hash)"""
        return {
            'id': self.id,
            'email': self.email,
            'firstName': self.first_name,
            'lastName': self.last_name,
            'birthday': self.birthday,
            'phone': self.phone,
            'phoneVerified': self.phone_verified,
            'emailVerified': self.email_verified,
            'createdAt': self.created_at
        }

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using bcrypt (for new users)"""
        # Generate salt and hash password
        salt = bcrypt.gensalt()
        password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)
        # Return as string (decode bytes)
        return password_hash.decode('utf-8')

    @staticmethod
    def _hash_password_sha256(password: str) -> str:
        """Legacy SHA-256 hashing (for backward compatibility)"""
        return hashlib.sha256(password.encode()).hexdigest()

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """
        Verify a password against its hash.
        Supports both bcrypt (new) and SHA-256 (legacy) for backward compatibility.
        """
        # Try bcrypt first (new format)
        try:
            if bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8')):
                return True
        except (ValueError, Exception):
            # Not a bcrypt hash, try SHA-256
            pass

        # Try SHA-256 (legacy format for backward compatibility)
        try:
            sha256_hash = User._hash_password_sha256(password)
            if sha256_hash == password_hash:
                return True
        except Exception:
            pass

        return False

    @staticmethod
    def from_dict(data: dict):
        """Create user from dictionary"""
        return User(
            id=data.get('id', ''),
            email=data.get('email', ''),
            password_hash=data.get('passwordHash', ''),
            first_name=data.get('firstName', ''),
            last_name=data.get('lastName', ''),
            birthday=data.get('birthday', ''),
            phone=data.get('phone'),
            phone_verified=data.get('phoneVerified', False),
            email_verified=data.get('emailVerified', True),
            created_at=data.get('createdAt')
        )
