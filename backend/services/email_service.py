import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config.config import Config
from typing import Optional

class EmailService:
    """Email service for sending invitations and verification emails"""

    @staticmethod
    def send_verification_email(to_email: str, verification_token: str, user_name: str = None) -> bool:
        """
        Send email verification link

        Args:
            to_email: Recipient email address
            verification_token: Unique verification token
            user_name: User's first name (optional)

        Returns:
            True if email sent successfully, False otherwise
        """
        # Get SMTP configuration
        smtp_host = getattr(Config, 'SMTP_HOST', None)
        smtp_port = getattr(Config, 'SMTP_PORT', 587)
        smtp_user = getattr(Config, 'SMTP_USER', None)
        smtp_password = getattr(Config, 'SMTP_PASSWORD', None)
        from_email = getattr(Config, 'FROM_EMAIL', 'noreply@familytree.app')
        frontend_url = getattr(Config, 'FRONTEND_URL', 'http://localhost:5173')

        # If SMTP not configured, print to console (development mode)
        if not smtp_host or not smtp_user or not smtp_password:
            print("\n" + "=" * 70)
            print("EMAIL VERIFICATION - DEVELOPMENT MODE (SMTP not configured)")
            print("=" * 70)
            print(f"To: {to_email}")
            print(f"Subject: Verify your email address")
            print()
            greeting = f"Hi {user_name}!" if user_name else "Hi!"
            print(greeting)
            print()
            print("Thanks for registering! Please verify your email address.")
            print()
            print(f"Verification URL:")
            print(f"{frontend_url}/verify-email/{verification_token}")
            print()
            print("This link expires in 24 hours.")
            print()
            print("If you didn't create an account, please ignore this email.")
            print("=" * 70)
            return True

        try:
            # Create email
            subject = "Verify your email address - Build your family connections"

            # Verification URL
            verify_url = f"{frontend_url}/verify-email/{verification_token}"

            greeting = f"Hi {user_name}!" if user_name else "Hi!"

            body = f"""
{greeting}

Thanks for registering for Build your family connections!

Please verify your email address by clicking the link below:
{verify_url}

This link expires in 24 hours.

If you didn't create an account, please ignore this email.

Best regards,
The Family Connections Team
            """

            msg = MIMEMultipart()
            msg['From'] = from_email
            msg['To'] = to_email
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain'))

            # Send email
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

            print(f"✓ Verification email sent to {to_email}")
            return True

        except Exception as e:
            print(f"✗ Failed to send verification email: {e}")
            return False

    @staticmethod
    def send_invitation(invitation, person) -> bool:
        """
        Send invitation email

        Args:
            invitation: Invitation object
            person: Person object being invited to claim

        Returns:
            True if email sent successfully, False otherwise
        """
        # Get SMTP configuration
        smtp_host = getattr(Config, 'SMTP_HOST', None)
        smtp_port = getattr(Config, 'SMTP_PORT', 587)
        smtp_user = getattr(Config, 'SMTP_USER', None)
        smtp_password = getattr(Config, 'SMTP_PASSWORD', None)
        from_email = getattr(Config, 'FROM_EMAIL', 'noreply@familytree.app')
        frontend_url = getattr(Config, 'FRONTEND_URL', 'http://localhost:5173')

        # If SMTP not configured, print to console (development mode)
        if not smtp_host or not smtp_user or not smtp_password:
            print("\n" + "=" * 70)
            print("EMAIL SERVICE - DEVELOPMENT MODE (SMTP not configured)")
            print("=" * 70)
            print(f"To: {invitation.recipient_email}")
            print(f"Subject: You've been invited to claim your profile in the family tree")
            print()
            print(f"Hi!")
            print()
            print(f"You've been invited to claim your profile in the family tree.")
            print()
            print(f"Person: {person.first_name} {person.last_name}")
            print(f"Birthday: {person.birthday}")
            print()
            print(f"Invitation URL:")
            print(f"{frontend_url}/invite/{invitation.token}")
            print()
            print(f"This invitation expires in 7 days.")
            print("=" * 70)
            return True

        try:
            # Create email
            subject = "You've been invited to claim your profile in the family tree"

            # Invitation URL
            invite_url = f"{frontend_url}/invite/{invitation.token}"

            body = f"""
Hi!

You've been invited to claim your profile in the family tree.

Person: {person.first_name} {person.last_name}
Birthday: {person.birthday}

Click the link below to get started:
{invite_url}

This invitation expires in 7 days.

Best regards,
Family Tree Team
            """

            msg = MIMEMultipart()
            msg['From'] = from_email
            msg['To'] = invitation.recipient_email
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain'))

            # Send email
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

            print(f"✓ Invitation email sent to {invitation.recipient_email}")
            return True

        except Exception as e:
            print(f"✗ Failed to send invitation email: {e}")
            return False
