import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import FamilyView from './FamilyView';
import FamilyTreeGraph from './FamilyTreeGraph';
import MyFamily from './MyFamily';
import EditProfile from './EditProfile';
import ReviewLinks from './ReviewLinks';
import ContactQuestion from './ContactQuestion';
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

  // Desktop: the line between the chat and the family can be dragged; the width is remembered.
  // (Phones have their own handle under the chat, in FamilyAssistant.)
  const contentRef = useRef<HTMLDivElement>(null);
  const [chatWidth, setChatWidth] = useState<number | null>(() => {
    const saved = Number(localStorage.getItem('chatWidth'));
    return saved > 0 ? saved : null;
  });
  const widthLimits = () => {
    const total = contentRef.current?.clientWidth || window.innerWidth;
    return { min: 280, max: Math.max(320, total - 360) }; // always leave the family some room
  };
  const clampWidth = (w: number) => {
    const { min, max } = widthLimits();
    return Math.round(Math.min(max, Math.max(min, w)));
  };
  const startResize = (e: React.PointerEvent<HTMLDivElement>) => {
    const box = contentRef.current;
    if (!box) return;
    e.preventDefault();
    const left = box.getBoundingClientRect().left;
    const divider = e.currentTarget;
    divider.setPointerCapture(e.pointerId);
    document.body.classList.add('is-resizing');
    const move = (ev: PointerEvent) => setChatWidth(clampWidth(ev.clientX - left));
    const up = () => {
      divider.removeEventListener('pointermove', move);
      divider.removeEventListener('pointerup', up);
      divider.removeEventListener('pointercancel', up);
      document.body.classList.remove('is-resizing');
      setChatWidth((w) => {
        if (w) localStorage.setItem('chatWidth', String(w));
        return w;
      });
    };
    divider.addEventListener('pointermove', move);
    divider.addEventListener('pointerup', up);
    divider.addEventListener('pointercancel', up);
  };
  const resizeByKey = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? 80 : 20;
    const now = chatWidth ?? contentRef.current?.querySelector('.family-assistant')?.clientWidth ?? 400;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      const w = clampWidth(now + (e.key === 'ArrowRight' ? step : -step));
      setChatWidth(w);
      localStorage.setItem('chatWidth', String(w));
    }
  };
  const resetWidth = () => {
    setChatWidth(null);
    localStorage.removeItem('chatWidth');
  };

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

      <div
        className="dashboard-content"
        ref={contentRef}
        style={chatWidth ? ({ '--chat-w': `${chatWidth}px` } as React.CSSProperties) : undefined}
        onClick={() => menuOpen && setMenuOpen(false)}
      >
        <FamilyAssistant onChanged={changedHere} />
        <div
          className="dashboard-divider"
          role="separator"
          aria-orientation="vertical"
          aria-label="Drag to change the width of the chat"
          title="Drag to resize · double-click for the normal width"
          tabIndex={0}
          onPointerDown={startResize}
          onDoubleClick={resetWidth}
          onKeyDown={resizeByKey}
        />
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

      <ContactQuestion />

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
