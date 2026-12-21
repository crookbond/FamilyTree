import React, { useEffect, useRef, useState } from 'react';
import { assistantAPI, AssistantResult, PlanPreview as Preview } from '../services/api';
import PlanPreview from './PlanPreview';
import './FamilyAssistant.css';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  results?: AssistantResult[];
  pendingId?: string | null;
  preview?: Preview | null;
  settled?: boolean;
  /** seconds since 1970 */
  at?: number;
  /** this reply changed the tree */
  changed?: boolean;
}

/** Only the last half hour is sent along as context: "his" shouldn't reach back to last week. */
const CONTEXT_SECONDS = 30 * 60;

const now = () => Date.now() / 1000;

function dayLabel(at: number): string {
  const d = new Date(at * 1000);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

const EXAMPLES = [
  'Who is my great-grandfather?',
  'Who are my aunts?',
  'मेरे चाचा कौन हैं?',
  'mere mama kaun hain',
  "My dad's brother is Ramesh Dube",
];

/** Same as the server's limit: a paragraph about a whole branch of the family fits. */
const MAX_CHARS = 5000;

interface Props {
  onChanged?: () => void;
}

/** Ask about relatives, or add them, by typing a sentence in any language. */
const FamilyAssistant: React.FC<Props> = ({ onChanged }) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  // On phones the chat keeps to the top third of the screen. It grows on its own while it shows
  // a change to confirm or a list of people, and shrinks back after; the bar under it also
  // drags it bigger or smaller (a tap toggles). Desktop ignores all this: there it's a column.
  const [big, setBig] = useState(false);
  const [dragged, setDragged] = useState<number | null>(null); // height in px, while it's been dragged
  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last || last.role !== 'assistant') return;
    setBig(Boolean((last.pendingId && !last.settled) || last.preview || last.results?.length));
    setDragged(null);
  }, [messages]);
  const sectionRef = useRef<HTMLElement>(null);
  const drag = useRef<{ startY: number; startH: number; moved: boolean } | null>(null);
  const onHandleDown = (e: React.PointerEvent) => {
    const el = sectionRef.current;
    if (!el) return;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    drag.current = { startY: e.clientY, startH: el.getBoundingClientRect().height, moved: false };
  };
  const onHandleMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const dy = e.clientY - d.startY;
    if (Math.abs(dy) > 4) d.moved = true;
    if (d.moved) {
      const vh = window.innerHeight;
      setDragged(Math.min(Math.max(d.startH + dy, vh * 0.15), vh * 0.85));
    }
  };
  const onHandleUp = () => {
    const d = drag.current;
    drag.current = null;
    if (d && !d.moved) {
      setDragged(null);
      setBig((b) => !b);
    }
  };

  // the conversation so far, kept on the server
  useEffect(() => {
    let live = true;
    assistantAPI
      .history()
      .then(({ data }) => {
        if (!live) return;
        const saved: Message[] = data.messages.map((m) => ({
          role: m.role,
          text: m.text,
          results: m.results,
          preview: m.preview,
          pendingId: m.pendingId,
          settled: !m.pendingId || m.pendingId !== data.pendingId,
          at: m.at,
          changed: m.changed,
        }));
        setMessages((prev) => [...saved, ...prev]);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  const clearHistory = async () => {
    if (!window.confirm('Clear your conversation with the assistant? Changes to the tree stay.')) return;
    try {
      await assistantAPI.clearHistory();
      setMessages([]);
    } catch {
      /* keep what is shown */
    }
  };

  // newest at the bottom; the saved conversation jumps there at once, after its drawings have laid out
  const shownOnce = useRef(false);
  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    const behavior = shownOnce.current ? 'smooth' : 'auto';
    shownOnce.current = messages.length > 0;
    const frame = requestAnimationFrame(() => el.scrollTo({ top: el.scrollHeight, behavior }));
    return () => cancelAnimationFrame(frame);
  }, [messages]);

  const push = (m: Message) => setMessages((prev) => [...prev, { at: now(), ...m }]);

  const settlePending = () =>
    setMessages((prev) => prev.map((m) => (m.pendingId ? { ...m, settled: true } : m)));

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || busy) return;
    setInput('');
    push({ role: 'user', text: message });
    setBusy(true);
    try {
      const history = messages
        .filter((m) => !m.at || now() - m.at < CONTEXT_SECONDS)
        .slice(-6)
        .map((m) => ({ role: m.role, text: m.text }));
      const { data } = await assistantAPI.ask(message, history);
      if (!data.pending) settlePending();
      push({ role: 'assistant', text: data.reply || data.error || '…', results: data.results, pendingId: data.pending?.id, preview: data.pending?.preview, changed: data.changed });
      if (data.changed) onChanged?.();
    } catch (err: any) {
      push({ role: 'assistant', text: err.response?.data?.error || 'Something went wrong. Please try again.' });
    } finally {
      setBusy(false);
    }
  };

  const decide = async (pendingId: string, yes: boolean) => {
    setBusy(true);
    settlePending();
    try {
      const { data } = yes ? await assistantAPI.confirm(pendingId) : await assistantAPI.cancel();
      push({ role: 'assistant', text: data.reply, changed: data.changed });
      if (yes && data.changed) onChanged?.();
    } catch (err: any) {
      push({ role: 'assistant', text: err.response?.data?.error || 'Something went wrong. Please try again.' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      ref={sectionRef}
      className={`family-assistant${big ? ' fa-big' : ''}${dragged !== null ? ' fa-dragged' : ''}`}
      style={dragged !== null ? ({ '--fa-h': `${dragged}px` } as React.CSSProperties) : undefined}
      aria-label="Family assistant"
    >
      <div className="fa-header">
        <h2>Ask or tell</h2>
        <span className="fa-hint">Type in English, हिन्दी, Hinglish, मराठी, বাংলা, தமிழ், తెలుగు, ગુજરાતી or ਪੰਜਾਬੀ</span>
        {messages.length > 0 && (
          <button type="button" className="fa-clear" onClick={clearHistory} disabled={busy}>
            Clear history
          </button>
        )}
      </div>

      {messages.length > 0 && (
        <div className="fa-messages" ref={listRef}>
          {messages.map((m, i) => (
            <React.Fragment key={i}>
            {m.at && (i === 0 || !messages[i - 1].at || dayLabel(messages[i - 1].at!) !== dayLabel(m.at)) && (
              <div className="fa-day">{dayLabel(m.at)}</div>
            )}
            <div className={`fa-msg fa-${m.role}`}>
              <div className={`fa-bubble${m.preview ? ' fa-wide' : ''}`}>
                {m.text.split('\n').map((line, j) => (
                  <p key={j}>{line}</p>
                ))}
                {m.results && m.results.length > 0 && (
                  <ul className="fa-results">
                    {m.results.map((r) => (
                      <li key={r.id}>
                        <strong>{r.name}</strong>
                        <span className="fa-term">{r.term}</span>
                        {r.detail && r.detail !== r.term && <span className="fa-detail">{r.detail}</span>}
                        {r.birthday && <span className="fa-born">b. {r.birthday.slice(0, 4)}</span>}
                      </li>
                    ))}
                  </ul>
                )}
                {m.preview && <PlanPreview preview={m.preview} />}
                {m.pendingId && !m.settled && (
                  <div className="fa-actions">
                    <button className="fa-yes" disabled={busy} onClick={() => decide(m.pendingId!, true)}>
                      Yes, do it
                    </button>
                    <button className="fa-no" disabled={busy} onClick={() => decide(m.pendingId!, false)}>
                      Cancel
                    </button>
                  </div>
                )}
                {m.changed && <span className="fa-saved">Saved to your tree</span>}
              </div>
            </div>
            </React.Fragment>
          ))}
          {busy && (
            <div className="fa-msg fa-assistant">
              <div className="fa-bubble fa-typing">…</div>
            </div>
          )}
        </div>
      )}

      <form
        className="fa-form"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <textarea
          className="fa-input"
          value={input}
          rows={1}
          maxLength={MAX_CHARS}
          onChange={(e) => {
            setInput(e.target.value);
            // grow with the text, up to about ten lines
            e.target.style.height = 'auto';
            e.target.style.height = `${Math.min(e.target.scrollHeight, 240)}px`;
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send(input);
              (e.target as HTMLTextAreaElement).style.height = 'auto';
            }
          }}
          placeholder="Ask anything, add someone, or fix the tree…"
          enterKeyHint="send"
          autoComplete="off"
          aria-label="Message"
          disabled={busy}
        />
        <button className="fa-send" type="submit" disabled={busy || !input.trim()}>
          Send
        </button>
      </form>

      <button
        type="button"
        className="fa-size-handle"
        aria-label={big ? 'Make the chat smaller' : 'Make the chat bigger'}
        title="Drag to resize, tap to make bigger or smaller"
        onPointerDown={onHandleDown}
        onPointerMove={onHandleMove}
        onPointerUp={onHandleUp}
        onPointerCancel={() => (drag.current = null)}
      >
        <span />
      </button>

      {messages.length === 0 && (
        <div className="fa-examples">
          {EXAMPLES.map((e) => (
            <button key={e} className="fa-chip" onClick={() => send(e)} disabled={busy}>
              {e}
            </button>
          ))}
        </div>
      )}
    </section>
  );
};

export default FamilyAssistant;
