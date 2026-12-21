import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AiOptions, AiRequest, PhotoSource, Pictures, Visibility, picturesAPI } from '../services/api';

/*
 * A playground for imagining someone from their relatives' photos: pick relatives and how much
 * the result should look like each, the age, style, expression and features, the model, and how
 * many variations. Every attempt stays in the gallery below until you save one or close.
 * With a free model, "Live" re-imagines a moment after each change.
 */

interface Props {
  personId: string;
  firstName: string;
  onSaved: (p: Pictures) => void;
}

interface Attempt {
  draftId: string;
  url: string;
  seed: number;
  label: string;
  canShare: boolean;
  saved?: Visibility;
}

const STYLE_LABEL: Record<string, string> = {
  photo: 'Photo', vintage: 'Vintage', painting: 'Painting', sketch: 'Sketch', cartoon: 'Cartoon',
};
const EXPRESSION_LABEL: Record<string, string> = {
  smiling: '😊 Smiling', neutral: '😐 Calm', serious: '🧐 Serious', laughing: '😄 Laughing',
};
const FEATURE_LABEL: Record<string, string> = {
  glasses: '👓 Glasses', moustache: 'Moustache', beard: 'Beard', grey_hair: 'Grey hair',
  long_hair: 'Long hair', short_hair: 'Short hair', head_covering: 'Head covering', jewellery: 'Jewellery',
};
const CLASHES: Record<string, string> = { long_hair: 'short_hair', short_hair: 'long_hair' };

const errorOf = (err: any, fallback: string) => err?.response?.data?.error || fallback;
const pick = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)];

const ImagineStudio: React.FC<Props> = ({ personId, firstName, onSaved }) => {
  const [opts, setOpts] = useState<AiOptions | null>(null);
  const [sources, setSources] = useState<PhotoSource[] | null>(null);
  const [weights, setWeights] = useState<Record<string, number>>({}); // chosen relatives -> 0..100
  const [age, setAge] = useState(35);
  const [style, setStyle] = useState('photo');
  const [expression, setExpression] = useState('neutral');
  const [features, setFeatures] = useState<string[]>([]);
  const [note, setNote] = useState('');
  const [model, setModel] = useState('');
  const [count, setCount] = useState(1);
  const [seed, setSeed] = useState<number | null>(null); // kept framing
  const [live, setLive] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [prompt, setPrompt] = useState('');
  const [attempts, setAttempts] = useState<Attempt[]>([]);

  useEffect(() => {
    Promise.all([picturesAPI.aiOptions(personId), picturesAPI.sources(personId)])
      .then(([o, s]) => {
        setOpts(o.data);
        setAge(o.data.defaultAge);
        setModel((o.data.models.find((m) => m.default) || o.data.models[0])?.name || '');
        setSources(s.data);
        const start = s.data.filter((x) => x.blood).slice(0, 2);
        setWeights(Object.fromEntries(start.map((x) => [x.id, 50])));
      })
      .catch((err) => setError(errorOf(err, 'Could not load the imagine controls')));
  }, [personId]);

  const chosen = useMemo(() => (sources || []).filter((s) => s.id in weights), [sources, weights]);
  const total = chosen.reduce((sum, s) => sum + weights[s.id], 0) || 1;
  const modelInfo = opts?.models.find((m) => m.name === model);
  const freeModel = model === 'stub';

  const toggleSource = (id: string) => {
    setWeights((w) => {
      if (id in w) {
        const { [id]: _, ...rest } = w;
        return rest;
      }
      if (Object.keys(w).length >= (opts?.maxSources || 6)) return w;
      return { ...w, [id]: 50 };
    });
  };

  const toggleFeature = (f: string) =>
    setFeatures((fs) => (fs.includes(f) ? fs.filter((x) => x !== f) : [...fs.filter((x) => x !== CLASHES[f]), f]));

  const imagine = useCallback(
    async (override?: Partial<{ count: number; seed: number | null; style: string; expression: string;
      features: string[]; age: number; weights: Record<string, number> }>) => {
      const w = override?.weights || weights;
      const list = Object.entries(w).map(([id, weight]) => ({ id, weight }));
      if (!list.length || !list.some((x) => x.weight > 0)) {
        setError('Choose at least one relative and give them some look-alike share');
        return;
      }
      setBusy(true);
      setError('');
      const keep = override?.seed !== undefined ? override.seed : seed;
      const body: AiRequest & { age: number; style: string } = {
        sources: list,
        age: override?.age ?? age,
        style: override?.style ?? style,
        expression: override?.expression ?? expression,
        features: override?.features ?? features,
        note,
        model,
        count: override?.count ?? count,
        ...(keep != null && (override?.count ?? count) === 1 ? { seed: keep } : {}),
      };
      try {
        const { data } = await picturesAPI.generate(personId, body);
        setPrompt(data.prompt);
        const label = `${STYLE_LABEL[body.style]} · age ${body.age}`;
        setAttempts((a) =>
          [...data.drafts.map((d) => ({ ...d, label, canShare: data.canShare })), ...a].slice(0, 24)
        );
      } catch (err) {
        setError(errorOf(err, 'Could not imagine a picture'));
      } finally {
        setBusy(false);
      }
    },
    [weights, age, style, expression, features, note, model, count, seed, personId]
  );

  // Live: with a free model, re-imagine a moment after any change (one picture, same framing)
  const liveKey = JSON.stringify([weights, age, style, expression, features, model]);
  useEffect(() => {
    if (!opts || !sources || !live || !freeModel || chosen.length === 0) return;
    const t = setTimeout(() => {
      const s = seed ?? attempts[0]?.seed ?? null;
      imagine({ count: 1, seed: s });
    }, 600);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveKey, live, freeModel, opts, sources]);

  const surprise = () => {
    if (!opts || !sources || sources.length === 0) return;
    const blood = sources.filter((s) => s.blood);
    const pool = (blood.length ? blood : sources).slice(0, 8);
    const n = Math.min(pool.length, 1 + Math.floor(Math.random() * 3));
    const picked = [...pool].sort(() => Math.random() - 0.5).slice(0, n);
    const w = Object.fromEntries(picked.map((s) => [s.id, 20 + Math.floor(Math.random() * 81)]));
    const f = opts.features.filter(() => Math.random() < 0.2).filter((x, _, all) => !all.includes(CLASHES[x]) || x < CLASHES[x]);
    const st = pick(opts.styles);
    const ex = pick(opts.expressions);
    const ag = Math.max(1, Math.min(100, opts.defaultAge + Math.round((Math.random() - 0.5) * 30)));
    setWeights(w);
    setFeatures(f);
    setStyle(st);
    setExpression(ex);
    setAge(ag);
    setSeed(null);
    if (!(live && freeModel)) imagine({ weights: w, features: f, style: st, expression: ex, age: ag, seed: null });
  };

  const save = async (a: Attempt, visibility: Visibility) => {
    setBusy(true);
    setError('');
    try {
      const { data } = await picturesAPI.saveAi(personId, a.draftId, visibility);
      setAttempts((xs) => xs.map((x) => (x.draftId === a.draftId ? { ...x, saved: visibility } : x)));
      onSaved(data);
    } catch (err) {
      setError(errorOf(err, 'Could not save that picture'));
    } finally {
      setBusy(false);
    }
  };

  if (error && !opts) return <div className="pics-error">{error}</div>;
  if (!opts || !sources) return <div className="pics-muted">Getting the studio ready…</div>;
  if (sources.length === 0)
    return (
      <p className="pics-muted">
        No relatives of {firstName} have a photo yet. Add one to a parent, sibling, grandparent or cousin first.
      </p>
    );

  const yearAt = opts.birthYear ? opts.birthYear + age : null;

  return (
    <div className="studio">
      {/* who they take after */}
      <section>
        <h4>Takes after</h4>
        <div className="pics-sources">
          {sources.map((s) => {
            const on = s.id in weights;
            return (
              <button key={s.id} className={`pics-source ${on ? 'on' : ''}`} aria-pressed={on} onClick={() => toggleSource(s.id)}>
                <img src={s.photoUrl} alt="" />
                <span className="pics-source-name">{s.name.split(' ')[0]}</span>
                <span className="pics-source-rel">{s.relation}</span>
                {on && <span className="studio-share">{Math.round((100 * weights[s.id]) / total)}%</span>}
              </button>
            );
          })}
        </div>
        {chosen.length > 1 && (
          <div className="studio-weights">
            {chosen.map((s) => (
              <label key={s.id} className="studio-slider">
                <span>
                  Like {s.name.split(' ')[0]} <em>({s.relation})</em>
                </span>
                <input type="range" min={0} max={100} step={5} value={weights[s.id]}
                  aria-label={`How much like ${s.name}`}
                  onChange={(e) => setWeights((w) => ({ ...w, [s.id]: Number(e.target.value) }))} />
                <b>{Math.round((100 * weights[s.id]) / total)}%</b>
              </label>
            ))}
          </div>
        )}
      </section>

      {/* age */}
      <section>
        <label className="studio-slider studio-age">
          <span>
            Age <b>{age}</b>
            {yearAt ? <em> · around {yearAt}</em> : null}
          </span>
          <input type="range" min={1} max={100} value={age} aria-label="Age" onChange={(e) => setAge(Number(e.target.value))} />
        </label>
      </section>

      {/* look */}
      <section>
        <h4>Style</h4>
        <div className="studio-chips" role="radiogroup" aria-label="Style">
          {opts.styles.map((s) => (
            <button key={s} role="radio" aria-checked={style === s} className={style === s ? 'on' : ''} onClick={() => setStyle(s)}>
              {STYLE_LABEL[s] || s}
            </button>
          ))}
        </div>
        <h4>Expression</h4>
        <div className="studio-chips" role="radiogroup" aria-label="Expression">
          {opts.expressions.map((x) => (
            <button key={x} role="radio" aria-checked={expression === x} className={expression === x ? 'on' : ''}
              onClick={() => setExpression(x)}>
              {EXPRESSION_LABEL[x] || x}
            </button>
          ))}
        </div>
        <h4>Features</h4>
        <div className="studio-chips">
          {opts.features.map((f) => (
            <button key={f} aria-pressed={features.includes(f)} className={features.includes(f) ? 'on' : ''} onClick={() => toggleFeature(f)}>
              {FEATURE_LABEL[f] || f}
            </button>
          ))}
        </div>
        <input className="pics-input" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)}
          placeholder="Anything else? e.g. wearing a kurta, at a wedding" />
      </section>

      {/* model and run */}
      <section>
        <div className="studio-row">
          <label className="studio-select">
            Model
            <select value={model} onChange={(e) => setModel(e.target.value)}>
              {opts.models.map((m) => (
                <option key={m.name} value={m.name} disabled={!m.available}>
                  {m.label}
                  {m.available ? '' : ' (not set up)'}
                </option>
              ))}
            </select>
          </label>
          <div className="studio-chips studio-count" role="radiogroup" aria-label="Variations">
            {[1, 2, 4].map((n) => (
              <button key={n} role="radio" aria-checked={count === n} className={count === n ? 'on' : ''} onClick={() => setCount(n)}>
                {n === 1 ? '1 picture' : `${n} variations`}
              </button>
            ))}
          </div>
        </div>
        {modelInfo?.note && <p className="pics-note">{modelInfo.note}</p>}
        <div className="studio-row">
          <button className="pics-btn" disabled={busy || chosen.length === 0} onClick={() => imagine()}>
            {busy ? 'Imagining…' : count > 1 ? `Imagine ${count}` : 'Imagine'}
          </button>
          <button className="pics-btn pics-btn-soft" disabled={busy} onClick={surprise}>
            🎲 Surprise me
          </button>
          {freeModel && (
            <label className="studio-live">
              <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> Live
            </label>
          )}
        </div>
        {seed != null && (
          <p className="pics-muted">
            Keeping one picture's framing.{' '}
            <button className="studio-link" onClick={() => setSeed(null)}>
              Let it vary
            </button>
          </p>
        )}
        {prompt && (
          <details className="studio-prompt">
            <summary>What the model is told</summary>
            <p>{prompt}</p>
          </details>
        )}
      </section>

      {error && <div className="pics-error">{error}</div>}

      {/* everything tried so far */}
      {attempts.length > 0 && (
        <section>
          <h4>Your attempts</h4>
          <div className="studio-gallery">
            {attempts.map((a, i) => (
              <figure key={a.draftId} className={`studio-attempt ${i === 0 ? 'newest' : ''}`}>
                <img src={a.url} alt={`Imagined ${firstName}, ${a.label}`} />
                <figcaption>{a.label}</figcaption>
                {a.saved ? (
                  <div className="studio-saved">✓ Saved {a.saved === 'everyone' ? 'for everyone' : 'just for you'}</div>
                ) : (
                  <div className="studio-actions">
                    {a.canShare && (
                      <button disabled={busy} onClick={() => save(a, 'everyone')}>
                        Use for everyone
                      </button>
                    )}
                    <button disabled={busy} onClick={() => save(a, 'me')}>
                      Just for me
                    </button>
                    <button disabled={busy} className={seed === a.seed ? 'on' : ''} onClick={() => setSeed(seed === a.seed ? null : a.seed)}
                      title="Keep this framing and change only the controls">
                      {seed === a.seed ? '📌 Kept' : '📌 Keep framing'}
                    </button>
                  </div>
                )}
              </figure>
            ))}
          </div>
          <p className="pics-muted">
            {attempts[0].canShare
              ? 'Pictures you share are labelled with your name, and only you can change them.'
              : 'Someone else controls the shared picture here, so you can keep yours just for you.'}{' '}
            Unsaved attempts disappear after an hour.
          </p>
        </section>
      )}
    </div>
  );
};

export default ImagineStudio;
