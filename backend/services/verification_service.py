"""
Email Verification Service
Handles verification token generation, storage, and validation
"""
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict
import json


class VerificationService:
    """Handle email verification tokens"""

    # In-memory storage for development
    # TODO: Move to database (Neo4j) for production
    _tokens: Dict[str, dict] = {}

    @staticmethod
    def create_email_token(user_id: str, email: str) -> str:
        """
        Generate email verification token

        Args:
            user_id: User UUID
            email: Email address to verify

        Returns:
            Unique verification token
        """
        token = secrets.token_urlsafe(32)

        VerificationService._tokens[token] = {
            'user_id': user_id,
            'email': email.lower(),
            'type': 'email_verification',
            'created_at': datetime.now().isoformat(),
            'expires_at': (datetime.now() + timedelta(hours=24)).isoformat(),
            'verified': False
        }

        return token

    @staticmethod
    def verify_email_token(token: str) -> Optional[Dict]:
        """
        Verify email token and return user info

        Args:
            token: Verification token from email link

        Returns:
            User data if valid, None if invalid/expired
        """
        if token not in VerificationService._tokens:
            return None

        data = VerificationService._tokens[token]

        # Check if already verified
        if data['verified']:
            return None

        # Check expiration
        expires_at = datetime.fromisoformat(data['expires_at'])
        if datetime.now() > expires_at:
            return None

        # Mark as verified
        data['verified'] = True
        data['verified_at'] = datetime.now().isoformat()

        return {
            'user_id': data['user_id'],
            'email': data['email']
        }

    @staticmethod
    def resend_token(email: str) -> Optional[str]:
        """
        Resend verification token for an email

        Args:
            email: Email address

        Returns:
            New token if user found, None otherwise
        """
        email_lower = email.lower()

        # Find existing unverified token for this email
        for token, data in VerificationService._tokens.items():
            if data['email'] == email_lower and not data['verified']:
                # Invalidate old token
                data['verified'] = True

                # Create new token
                return VerificationService.create_email_token(
                    data['user_id'],
                    email
                )

        return None

    @staticmethod
    def is_email_verified(user_id: str) -> bool:
        """
        Check if user's email is verified

        Args:
            user_id: User UUID

        Returns:
            True if verified, False otherwise
        """
        for token, data in VerificationService._tokens.items():
            if data['user_id'] == user_id and data['verified']:
                return True

        return False

    @staticmethod
    def get_pending_verification(user_id: str) -> Optional[str]:
        """
        Get pending verification email for user

        Args:
            user_id: User UUID

        Returns:
            Email address if pending, None otherwise
        """
        for token, data in VerificationService._tokens.items():
            if data['user_id'] == user_id and not data['verified']:
                expires_at = datetime.fromisoformat(data['expires_at'])
                if datetime.now() < expires_at:
                    return data['email']

        return None

    @staticmethod
    def cleanup_expired_tokens():
        """Remove expired tokens from storage"""
        now = datetime.now()
        expired_tokens = []

        for token, data in VerificationService._tokens.items():
            expires_at = datetime.fromisoformat(data['expires_at'])
            if now > expires_at:
                expired_tokens.append(token)

        for token in expired_tokens:
            del VerificationService._tokens[token]

        return len(expired_tokens)

    @staticmethod
    def get_all_tokens() -> Dict[str, dict]:
        """Get all tokens (for debugging/admin purposes)"""
        return VerificationService._tokens.copy()
