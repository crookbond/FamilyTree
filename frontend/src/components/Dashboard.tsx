import React, { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import FamilyView from './FamilyView';
import FamilyTreeGraph from './FamilyTreeGraph';
import MyFamily from './MyFamily';
import EditProfile from './EditProfile';
import ReviewLinks from './ReviewLinks';
import FamilyAssistant from './FamilyAssistant';
import { linkAPI } from '../services/api';
import { useFamilyChanges } from '../hooks/useFamilyChanges';
import './Dashboard.css';

type ViewMode = 'family' | 'list' | 'graph';

const Dashboard: React.FC = () => {
  const { user, logout } = useAuth();
  const [viewMode, setViewMode] = useState<ViewMode>('family');
  const [showEditProfile, setShowEditProfile] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  // someone else changed the family: redraw quietly
  const syncChanges = useFamilyChanges(() => setRefreshKey((prev) => prev + 1));
  // you changed it: redraw, and note the new state so it isn't reported back as someone else's
  const changedHere = () => {
    setRefreshKey((prev) => prev + 1);
    syncChanges();
  };
  const [showReview, setShowReview] = useState(false);
  const [reviewCount, setReviewCount] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);

  // How many items in "Review my links" need an answer
  const loadReviewCount = useCallback(async () => {
    try {
      const { data } = await linkAPI.review();
      if (data.error) return setReviewCount(0);
      setReviewCount(data.toAnswer.length + data.competing.length + data.flagged.length + data.mergeSuggestions.length);
    } catch {
      setReviewCount(0);
    }
  }, []);

  useEffect(() => {
    loadReviewCount();
  }, [loadReviewCount, refreshKey]);

  return (
    <div className="dashboard">
      <nav className="dashboard-nav">
        <div className="nav-brand">
          <h1>
            <span className="brand-long">Build your family connections</span>
            <span className="brand-short">Family</span>
          </h1>
          <div className="nav-mobile-actions">
            <button onClick={() => setShowReview(true)} className="nav-icon-btn" aria-label="Review links">
              Review
              {reviewCount > 0 && <span className="nav-badge">{reviewCount}</span>}
            </button>
            <button
              onClick={() => setMenuOpen((o) => !o)}
              className="nav-icon-btn nav-menu-btn"
              aria-label="Menu"
              aria-expanded={menuOpen}
            >
              ☰
            </button>
          </div>
        </div>
        <div className="nav-controls">
          <div className="view-toggle">
            <button
              className={`view-btn ${viewMode === 'family' ? 'active' : ''}`}
              onClick={() => setViewMode('family')}
            >
              My Family
            </button>
            <button
              className={`view-btn ${viewMode === 'list' ? 'active' : ''}`}
              onClick={() => setViewMode('list')}
            >
              List View
            </button>
            <button
              className={`view-btn ${viewMode === 'graph' ? 'active' : ''}`}
              onClick={() => setViewMode('graph')}
            >
              Graph View
            </button>
          </div>
          <div className={`user-menu ${menuOpen ? 'open' : ''}`}>
            <span className="user-name">Welcome, {user?.firstName}!</span>
            <button onClick={() => setShowReview(true)} className="btn-edit-profile btn-review">
              Review links
              {reviewCount > 0 && <span className="nav-badge">{reviewCount}</span>}
            </button>
            <button
              onClick={() => {
                setMenuOpen(false);
                setShowEditProfile(true);
              }}
              className="btn-edit-profile"
            >
              Edit Profile
            </button>
            <button onClick={logout} className="btn-logout">
              Logout
            </button>
          </div>
        </div>
      </nav>

      <div className="dashboard-content" onClick={() => menuOpen && setMenuOpen(false)}>
        <FamilyAssistant onChanged={changedHere} />
        <main className="dashboard-main">
          {viewMode === 'family' ? (
            <MyFamily version={refreshKey} />
          ) : viewMode === 'list' ? (
            <FamilyView version={refreshKey} />
          ) : (
            <FamilyTreeGraph version={refreshKey} />
          )}
        </main>
      </div>

      {showReview && (
        <ReviewLinks
          onClose={() => setShowReview(false)}
          onChanged={changedHere}
        />
      )}

      {showEditProfile && (
        <EditProfile
          onClose={() => setShowEditProfile(false)}
          onProfileUpdated={() => {
            setRefreshKey((prev) => prev + 1);
          }}
        />
      )}
    </div>
  );
};

export default Dashboard;
