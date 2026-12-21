# Verification Requirements for Production Deployment

## Current Implementation Status

### ✅ What's Working Now

**Email Verification:**
- ✅ Email matching during registration (auto-claim if email matches existing person)
- ✅ Sets `emailVerified: true` flag in person.misc when matched
- ⚠️ **NO ACTUAL EMAIL VERIFICATION** - Just sets a flag, doesn't send emails

**Phone Verification:**
- ✅ Phone matching during registration (auto-claim if phone matches existing person)
- ✅ Sets `phoneVerified: false` flag in person.misc when matched
- ⚠️ **NO ACTUAL PHONE VERIFICATION** - Just sets a flag, doesn't send SMS

**What the Current Flow Does:**
```javascript
// Registration with email that matches existing person
1. User registers with email: "john@example.com"
2. System finds person node with same email in misc field
3. System auto-claims person for user
4. System sets emailVerified: true (WITHOUT actually sending verification email)
5. User is logged in immediately

// Registration with phone that matches existing person
1. User registers with phone: "+1234567890"
2. System finds person node with same phone in misc field
3. System auto-claims person for user
4. System sets phoneVerified: false (WITHOUT actually sending verification SMS)
5. User is logged in immediately (phone verification pending)
```

---

## ⚠️ Missing for Production

### 1. Email Verification Service

**What's Needed:**
- Send verification emails with unique tokens/links
- Store verification tokens with expiration
- Verify email when user clicks link or enters code
- Update `emailVerified` flag only after verification

**Current Code Location:**
- `services/email_service.py` exists but only for invitations
- Registration logic: `api/routes.py:140-257` (register endpoint)

---

### 2. Phone Verification Service (Twilio or Similar)

**What's Needed:**
- Send SMS verification codes
- Store verification codes with expiration
- Verify code when user enters it
- Update `phoneVerified` flag only after verification

**No Current Implementation** - Needs to be built

---

## 📋 Implementation Options

### Option A: Simple Email Verification (Recommended for MVP)

**Service:** SMTP (Gmail, SendGrid, AWS SES, Mailgun)

**Implementation Steps:**

#### 1. Add Environment Variables
```bash
# .env file
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
FROM_EMAIL=noreply@yourapp.com
FRONTEND_URL=https://yourapp.com
```

#### 2. Extend email_service.py
```python
def send_email_verification(user_email, verification_token):
    """Send verification email with token"""
    subject = "Verify your email address"
    verify_url = f"{Config.FRONTEND_URL}/verify-email/{verification_token}"

    body = f"""
    Hi!

    Please verify your email address by clicking the link below:
    {verify_url}

    This link expires in 24 hours.
    """
    # Send via SMTP (code exists in email_service.py)
```

#### 3. Create Verification Token Storage
```python
# Add to User model or create new table
verification_tokens = {
    'token': 'unique_random_string',
    'user_id': 'user_uuid',
    'email': 'user@example.com',
    'expires_at': datetime,
    'verified': false
}
```

#### 4. Add Verification Endpoints
```python
@app.route('/api/auth/verify-email/<token>', methods=['GET'])
def verify_email(token):
    # Find token in database
    # Check expiration
    # Update user.emailVerified = true
    # Return success
```

**Cost:** FREE (using Gmail SMTP) or $15-20/month (SendGrid/Mailgun)

---

### Option B: Phone Verification with Twilio

**Service:** Twilio Verify API

**Implementation Steps:**

#### 1. Install Twilio
```bash
pip install twilio
```

#### 2. Add to .env
```bash
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_VERIFY_SERVICE_SID=your_verify_service_sid
```

#### 3. Create phone_verification_service.py
```python
from twilio.rest import Client
from config.config import Config

class PhoneVerificationService:
    def __init__(self):
        self.client = Client(
            Config.TWILIO_ACCOUNT_SID,
            Config.TWILIO_AUTH_TOKEN
        )
        self.verify_service = Config.TWILIO_VERIFY_SERVICE_SID

    def send_verification_code(self, phone_number):
        """Send SMS verification code"""
        verification = self.client.verify \
            .v2 \
            .services(self.verify_service) \
            .verifications \
            .create(to=phone_number, channel='sms')

        return verification.status  # 'pending'

    def verify_code(self, phone_number, code):
        """Verify the code user entered"""
        verification_check = self.client.verify \
            .v2 \
            .services(self.verify_service) \
            .verification_checks \
            .create(to=phone_number, code=code)

        return verification_check.status == 'approved'
```

#### 4. Add Verification Endpoints
```python
@app.route('/api/auth/send-phone-verification', methods=['POST'])
def send_phone_verification():
    # Get phone from request
    # Call PhoneVerificationService.send_verification_code()
    # Return success

@app.route('/api/auth/verify-phone', methods=['POST'])
def verify_phone():
    # Get phone and code from request
    # Call PhoneVerificationService.verify_code()
    # Update person.misc.phoneVerified = true
    # Return success
```

**Cost:**
- $0.05 per SMS verification
- ~$5-15/month for 100-300 verifications

---

### Option C: Alternative Phone Services

**Alternatives to Twilio:**
1. **AWS SNS** - $0.00645 per SMS (cheaper)
2. **Vonage (Nexmo)** - $0.0071 per SMS
3. **MessageBird** - $0.0165 per SMS
4. **Plivo** - $0.0035 per SMS (cheapest)

All have similar APIs to Twilio.

---

## 🎯 Recommended Deployment Strategy

### Phase 1: MVP Launch (Minimal Changes)

**Current State is Acceptable if:**
- You trust your initial user base
- Manual verification is acceptable
- Email/phone matching is just a convenience feature

**What You Can Do:**
1. Keep current auto-claim logic
2. Add disclaimer: "Email verification pending - please check your email"
3. Add admin panel to manually verify users
4. Launch and gather users

### Phase 2: Add Email Verification

**Why Email First:**
- Cheaper (free with Gmail SMTP)
- More reliable than SMS
- Users expect email verification
- Lower risk of abuse

**Timeline:** 1-2 days of development

### Phase 3: Add Phone Verification (Optional)

**Only if:**
- You have budget for SMS costs
- Phone verification is critical for your use case
- You have significant phone-based auto-claiming

**Timeline:** 1-2 days of development

---

## 📊 Comparison Table

| Feature | Current | Email Verify | Phone Verify |
|---------|---------|--------------|--------------|
| Auto-claim on email match | ✅ Yes | ✅ Yes | ✅ Yes |
| Auto-claim on phone match | ✅ Yes | ✅ Yes | ✅ Yes |
| Verify email ownership | ❌ No | ✅ Yes | ✅ Yes |
| Verify phone ownership | ❌ No | ❌ No | ✅ Yes |
| Setup complexity | None | Easy | Medium |
| Monthly cost | $0 | $0-20 | $5-50 |
| Development time | 0 days | 1-2 days | 2-3 days |

---

## 🚀 Quick Start: Email Verification Implementation

If you want to add email verification now, here's the quick guide:

### 1. Update config.py
```python
import os

class Config:
    # Existing config...

    # Email verification
    SMTP_HOST = os.getenv('SMTP_HOST', 'smtp.gmail.com')
    SMTP_PORT = int(os.getenv('SMTP_PORT', 587))
    SMTP_USER = os.getenv('SMTP_USER')
    SMTP_PASSWORD = os.getenv('SMTP_PASSWORD')
    FROM_EMAIL = os.getenv('FROM_EMAIL', 'noreply@familytree.app')
    FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:5173')
```

### 2. Create services/verification_service.py
```python
import secrets
from datetime import datetime, timedelta
from typing import Optional

class VerificationService:
    """Handle email/phone verification tokens"""

    # In-memory storage (replace with database for production)
    tokens = {}

    @staticmethod
    def create_token(user_id: str, email: str) -> str:
        """Generate verification token"""
        token = secrets.token_urlsafe(32)
        VerificationService.tokens[token] = {
            'user_id': user_id,
            'email': email,
            'created_at': datetime.now(),
            'expires_at': datetime.now() + timedelta(hours=24),
            'verified': False
        }
        return token

    @staticmethod
    def verify_token(token: str) -> Optional[dict]:
        """Verify token and return user info"""
        if token not in VerificationService.tokens:
            return None

        data = VerificationService.tokens[token]

        if datetime.now() > data['expires_at']:
            return None  # Expired

        if data['verified']:
            return None  # Already used

        data['verified'] = True
        return data
```

### 3. Update routes.py register endpoint
```python
# After creating user (line 157)
user = neo4j_service.create_user(data)

# Generate verification token
from services.verification_service import VerificationService
from services.email_service import EmailService

verification_token = VerificationService.create_token(user.id, data['email'])

# Send verification email
EmailService.send_verification_email(
    to_email=data['email'],
    verification_token=verification_token
)

# Continue with matching logic...
# But set emailVerified: false initially
# Only set to true after verification
```

### 4. Add verification endpoint
```python
@app.route('/api/auth/verify-email/<token>', methods=['GET'])
def verify_email(token):
    """Verify email with token from email link"""
    from services.verification_service import VerificationService

    result = VerificationService.verify_token(token)

    if not result:
        return jsonify({'error': 'Invalid or expired token'}), 400

    # Update user's email verification status
    user = neo4j_service.get_user_by_id(result['user_id'])
    if user:
        # Update emailVerified flag
        # Update person.misc if auto-claimed
        return jsonify({'success': True, 'message': 'Email verified!'}), 200

    return jsonify({'error': 'User not found'}), 404
```

---

## 📝 Decision Guide

**Deploy WITHOUT verification if:**
- [ ] Small, trusted user base
- [ ] Internal family app only
- [ ] Manual user approval is acceptable
- [ ] Budget is $0

**Add EMAIL verification if:**
- [ ] Public-facing application
- [ ] Need to prevent spam/abuse
- [ ] Want to verify user identity
- [ ] Have $0-20/month budget

**Add PHONE verification if:**
- [ ] High-security requirements
- [ ] Phone is primary identifier
- [ ] SMS costs are acceptable ($5-50/month)
- [ ] Two-factor authentication needed

---

## 🔒 Security Considerations

**Current Implementation:**
- ✅ Password hashing with bcrypt
- ✅ User authentication working
- ⚠️ Email/phone claims are UNVERIFIED (trust-based)
- ⚠️ Anyone can claim a person if they know the email/phone

**With Email Verification:**
- ✅ Proves user owns the email address
- ✅ Prevents unauthorized claims
- ✅ Industry standard security

**With Phone Verification:**
- ✅ Proves user owns the phone number
- ✅ Highest level of identity verification
- ✅ Two-factor authentication possible

---

## Next Steps

1. **Review this document** - Decide which verification level you need
2. **Choose a service** - Email (SMTP) and/or Phone (Twilio)
3. **Set up accounts** - Get API credentials
4. **Implement verification** - Follow the quick start guide above
5. **Test thoroughly** - Use test emails/phones before production
6. **Deploy** - Update environment variables in production

---

**Questions to Consider:**
- What's your budget for verification? ($0 = email only, $10-50/month = both)
- How trusted is your user base? (family/friends = low risk, public = high risk)
- Is phone verification critical? (most apps only use email)
- Do you want to implement this before or after initial launch?
