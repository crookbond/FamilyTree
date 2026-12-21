import { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { BASE_PATH } from './basePath';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import Auth from './components/Auth';
import Dashboard from './components/Dashboard';
import StartTree from './components/StartTree';
import VerifyEmail from './components/VerifyEmail';
import InviteAccept from './pages/InviteAccept';
import Privacy from './pages/Privacy';
import { personAPI } from './services/api';
import './App.css';

function AppContent() {
  const { user, loading } = useAuth();
  const [hasClaimedNode, setHasClaimedNode] = useState(false);
  const [checkingClaim, setCheckingClaim] = useState(true);

  useEffect(() => {
    const checkUserClaim = async () => {
      if (!user) {
        setCheckingClaim(false);
        return;
      }

      try {
        const response = await personAPI.getAll();
        const userPerson = response.data.find((p) => p.claimedBy === user.id);
        setHasClaimedNode(!!userPerson);
      } catch (err) {
        console.error('Failed to check user claim:', err);
        setHasClaimedNode(false);
      } finally {
        setCheckingClaim(false);
      }
    };

    checkUserClaim();
  }, [user]);

  if (loading || checkingClaim) {
    return (
      <div className="App">
        <div className="loading-screen">Loading...</div>
      </div>
    );
  }

  return (
    <div className="App">
      <Routes>
        {/* Public routes */}
        <Route path="/invite/:token" element={<InviteAccept />} />
        <Route path="/verify-email/:token" element={<VerifyEmail />} />
        <Route path="/privacy" element={<Privacy />} />

        {/* Protected routes */}
        <Route
          path="/"
          element={
            !user ? (
              <Auth />
            ) : !hasClaimedNode ? (
              <StartTree onStarted={() => setHasClaimedNode(true)} />
            ) : (
              <Navigate to="/dashboard" replace />
            )
          }
        />
        <Route
          path="/dashboard"
          element={
            user && hasClaimedNode ? (
              <Dashboard />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />

        {/* Catch all - redirect to home */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}

function App() {
  return (
    <AuthProvider>
      <Router basename={BASE_PATH || undefined}>
        <AppContent />
      </Router>
    </AuthProvider>
  );
}

export default App;
