import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import api from '../services/api';
import './VerifyEmail.css';

const VerifyEmail: React.FC = () => {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const [status, setStatus] = useState<'verifying' | 'success' | 'error'>('verifying');
  const [message, setMessage] = useState('Verifying your email...');
  const [error, setError] = useState('');

  useEffect(() => {
    verifyEmail();
  }, [token]);

  const verifyEmail = async () => {
    if (!token) {
      setStatus('error');
      setError('Invalid verification link');
      return;
    }

    try {
      const response = await api.get(`/auth/verify-email/${token}`);

      if (response.data.success) {
        setStatus('success');
        setMessage('Email verified successfully!');

        // Redirect to login after 3 seconds
        setTimeout(() => {
          navigate('/');
        }, 3000);
      }
    } catch (err: any) {
      setStatus('error');
      setError(err.response?.data?.message || 'Verification failed. The link may be invalid or expired.');
    }
  };

  const handleResend = () => {
    // Navigate to a resend verification page or show a form
    navigate('/');
  };

  return (
    <div className="verify-email-container">
      <div className="verify-email-box">
        {status === 'verifying' && (
          <>
            <div className="spinner"></div>
            <h2>Verifying Your Email</h2>
            <p>Please wait while we verify your email address...</p>
          </>
        )}

        {status === 'success' && (
          <>
            <div className="success-icon">✓</div>
            <h2>Email Verified!</h2>
            <p>{message}</p>
            <p className="redirect-message">Redirecting you to the login page...</p>
            <button onClick={() => navigate('/')} className="btn-continue">
              Continue to Login
            </button>
          </>
        )}

        {status === 'error' && (
          <>
            <div className="error-icon">✗</div>
            <h2>Verification Failed</h2>
            <p className="error-message">{error}</p>
            <div className="error-actions">
              <button onClick={() => navigate('/')} className="btn-secondary">
                Back to Home
              </button>
              <button onClick={handleResend} className="btn-primary">
                Request New Link
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default VerifyEmail;
