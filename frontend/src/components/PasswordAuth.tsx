import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import './Auth.css';

// Email + password sign-in. Only on servers with PASSWORD_LOGIN on (the test database);
// the real site signs in with Google only (Auth.tsx).
const PasswordAuth: React.FC = () => {
  const { login, register, startSession } = useAuth();
  const [isLogin, setIsLogin] = useState(true);
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    firstName: '',
    lastName: '',
    birthday: '',
    phone: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [verificationStatus, setVerificationStatus] = useState<string | null>(null);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (isLogin) {
        await login({ email: formData.email, password: formData.password });
      } else {
        const result = await register({
          email: formData.email,
          password: formData.password,
          firstName: formData.firstName,
          lastName: formData.lastName,
          birthday: formData.birthday,
          phone: formData.phone || undefined, // Only include if provided
        });

        // Store verification status if provided
        if (result && result.verificationStatus) {
          setVerificationStatus(result.verificationStatus);
        }

        // Check if registration found a matching person that requires claiming
        // a profile that may be theirs is claimed only through an invite now: just sign in
        if (result && result.requiresClaim) {
          setLoading(false);
          startSession(result);
          return;
        }
        // Otherwise user is automatically logged in with new person node
      }
    } catch (err: any) {
      setError(err.response?.data?.error || 'Authentication failed');
      setLoading(false);
    }
  };

  return (
    <>
      <div className="password-auth">
        <div>
          <h3>{isLogin ? 'Test account sign-in' : 'Register a test account'}</h3>

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="email">Email</label>
            <input
              type="email"
              id="email"
              name="email"
              value={formData.email}
              onChange={handleChange}
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="password">Password</label>
            <input
              type="password"
              id="password"
              name="password"
              value={formData.password}
              onChange={handleChange}
              required
            />
          </div>

          {!isLogin && (
            <>
              <div className="form-group">
                <label htmlFor="firstName">First Name</label>
                <input
                  type="text"
                  id="firstName"
                  name="firstName"
                  value={formData.firstName}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="lastName">Last Name</label>
                <input
                  type="text"
                  id="lastName"
                  name="lastName"
                  value={formData.lastName}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="birthday">Birthday</label>
                <input
                  type="date"
                  id="birthday"
                  name="birthday"
                  value={formData.birthday}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="phone">Phone (Optional)</label>
                <input
                  type="tel"
                  id="phone"
                  name="phone"
                  value={formData.phone}
                  onChange={handleChange}
                  placeholder="+1234567890"
                />
                <small style={{ color: '#666', fontSize: '0.85em' }}>
                  For auto-claiming your profile if it exists
                </small>
              </div>
            </>
          )}

          {verificationStatus && (
            <div className={`verification-status ${verificationStatus}`}>
              {verificationStatus === 'email_verified' && (
                <p>✓ Email verified - Profile auto-claimed!</p>
              )}
              {verificationStatus === 'phone_pending' && (
                <p>⚠ Phone verification pending - Profile auto-claimed</p>
              )}
              {verificationStatus === 'manual_claim_required' && (
                <p>→ Profile match found - Please confirm to claim</p>
              )}
              {verificationStatus === 'new_node_created' && (
                <p>✓ New profile created successfully!</p>
              )}
            </div>
          )}

          {error && <div className="error-message">{error}</div>}

          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? 'Please wait...' : isLogin ? 'Login' : 'Register'}
          </button>
        </form>

        <div className="auth-switch">
          {isLogin ? (
            <p>
              Don't have an account?{' '}
              <button className="link-button" onClick={() => setIsLogin(false)}>
                Register
              </button>
            </p>
          ) : (
            <p>
              Already have an account?{' '}
              <button className="link-button" onClick={() => setIsLogin(true)}>
                Login
              </button>
            </p>
          )}
        </div>
        </div>
      </div>
    </>
  );
};

export default PasswordAuth;
