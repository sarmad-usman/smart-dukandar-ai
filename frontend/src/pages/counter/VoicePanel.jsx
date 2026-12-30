import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Icon, Input } from "../../ui";
import { useT } from "../../i18n";
import "./voice.css";

const BARS = 28;

function useLevels(stream, active) {
  const [levels, setLevels] = useState(() => Array(BARS).fill(0.08));
  useEffect(() => {
    if (!active || !stream) { setLevels(Array(BARS).fill(0.08)); return; }
    let raf, ctx;
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      const src = ctx.createMediaStreamSource(stream);
      const an = ctx.createAnalyser(); an.fftSize = 128; src.connect(an);
      const data = new Uint8Array(an.frequencyBinCount);
      const tick = () => {
        an.getByteFrequencyData(data);
        const step = Math.floor(data.length / BARS) || 1;
        setLevels(Array.from({ length: BARS }, (_, i) => Math.max(0.08, Math.min(1, (data[i * step] || 0) / 190))));
        raf = requestAnimationFrame(tick);
      };
      tick();
    } catch { /* no analyser: bars stay idle */ }
    return () => { cancelAnimationFrame(raf); try { ctx?.close(); } catch { /* ignore */ } };
  }, [stream, active]);
  return levels;
}

function useTimer(active) {
  const [s, setS] = useState(0);
  useEffect(() => {
    if (!active) { setS(0); return; }
    const t0 = Date.now();
    const id = setInterval(() => setS(Math.floor((Date.now() - t0) / 1000)), 250);
    return () => clearInterval(id);
  }, [active]);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export const SPEECH = [["ur", "اردو / پنجابی / سرائیکی"], ["en", "English"], ["ps", "پښتو"], ["sd", "سنڌي"], ["pa", "ਪੰਜਾਬੀ (Gurmukhi)"], ["auto", "Auto"]];

export default function VoicePanel({ voice, stream, onToggle, onText, typed, setTyped, limitHit, examples, speech, setSpeech }) {
  const t = useT();
  const rec = voice.state === "rec";
  const busy = voice.state === "busy";
  const levels = useLevels(stream, rec);
  const clock = useTimer(rec);
  const state = rec ? "rec" : busy ? "busy" : voice.tone === "bad" ? "err" : "idle";
  const title = rec ? t("counter.recording") : busy ? t("counter.processing") : t("counter.tapToSpeak");
  const statusLabel = rec ? t("counter.statusListening") : busy ? t("counter.processing") : t("counter.statusReady");
  return (
    <div className={`vp vp-${state}`}>
      <div className="vp-top"><span className={`vp-pill ${state}`}><i />{statusLabel}</span>{rec && <span className="vp-clock-pill">{clock}</span>}</div>
      <div className="vp-stage">
        <span className="vp-ring r1" /><span className="vp-ring r2" /><span className="vp-ring r3" />
        <button className="vp-mic" onClick={onToggle} disabled={busy} aria-pressed={rec} aria-label={title}>
          {busy ? <span className="spinner" style={{ width: 34, height: 34 }} /> : rec ? <span className="vp-stop" /> : <Icon name="mic" size={40} />}
        </button>
      </div>
      <label className="vp-lang"><span>{t("counter.speechLang")}</span>
        <select className="select" value={speech} onChange={(e) => setSpeech(e.target.value)} disabled={busy || rec} aria-label={t("counter.speechLang")}>
          {SPEECH.map(([k, name]) => <option key={k} value={k}>{k === "auto" ? t("counter.langAuto") : k === "en" ? t("counter.langEnglish") : name}</option>)}
        </select></label>
      <div className="vp-title" role="status">{title}</div>
      <div className="vp-sub">{rec ? t("counter.micRecHint") : busy ? <span className="vp-dots"><i /><i /><i /></span> : t("counter.micHint")}</div>
      {(rec || busy) && <div className="vp-wave" aria-hidden="true">
        {levels.map((l, i) => <i key={i} style={{ height: `${Math.round(l * 100)}%`, opacity: rec ? 0.55 + l * 0.45 : 0.3 }} />)}
      </div>}

      {voice.heard && <div className="vp-heard"><span className="vp-q"><Icon name="mic" size={14} /></span><div><small>{t("counter.heard")}</small><div dir="auto">{voice.heard}</div><button type="button" className="link-quiet" onClick={() => setTyped(voice.heard)}>{t("counter.fixHeard")}</button></div></div>}
      {voice.msg && <div className={`notice ${voice.tone}`} role="alert">{voice.msg}</div>}
      {voice.msg === t("counter.micDenied") && <div className="muted" style={{ fontSize: 13 }}>{t("counter.micHelp")}</div>}
      {limitHit && <div className="notice bad">{t("counter.voiceLimit")} <Link to="/plan" style={{ fontWeight: 700, textDecoration: "underline" }}>{t("counter.upgrade")}</Link></div>}

      <form className="vp-bar" onSubmit={(e) => { e.preventDefault(); onText(); }}>
        <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={t("counter.typePlaceholder")} aria-label={t("counter.orType")} maxLength={1500} disabled={busy || rec} />
        <Button type="submit" icon="send" disabled={!typed.trim() || busy || rec} aria-label={t("counter.send")} />
      </form>
      <div className="vp-try"><span>{t("counter.tryLabel")}</span>
        <div className="vp-chips" aria-label={t("counter.examples")}>
          {examples.map((x) => <button key={x} type="button" className="vp-chip" disabled={busy || rec} onClick={() => setTyped(x)}>{x}</button>)}
        </div>
      </div>
    </div>
  );
}
