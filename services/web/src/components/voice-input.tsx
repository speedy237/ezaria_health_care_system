"use client";
import { useEffect, useRef, useState } from "react";
import { Check, FileAudio, Mic, Square, X } from "lucide-react";

export interface VoiceLabels {
  dictate: string; stopRecording: string; recording: string; file: string; transcribing: string; draft: string;
  draftLead: string; use: string; discard: string; language: string; noMic: string; failed: string; warning: string;
  duration: string; // gabarit « {s} … {p} » construit cote serveur
}
interface Draft { transcript_id: string; text: string; language: string; duration_s: number; processing_s: number }
type St = { s: "idle" } | { s: "rec"; started: number } | { s: "busy" } | { s: "draft"; d: Draft; text: string } | { s: "error"; msg: string };

/** Dictee locale (Whisper) : le texte revient en BROUILLON a relire ; il n'est utilise
 *  qu'apres un clic explicite, et rien n'est soumis automatiquement. */
export function VoiceInput({ labels, onUse }: { labels: VoiceLabels; onUse: (text: string) => void }) {
  const [st, setSt] = useState<St>({ s: "idle" });
  const [secs, setSecs] = useState(0);
  const rec = useRef<MediaRecorder | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (st.s !== "rec") return;
    const id = setInterval(() => setSecs(Math.round((Date.now() - st.started) / 1000)), 250);
    return () => clearInterval(id);
  }, [st]);
  useEffect(() => () => rec.current?.stream.getTracks().forEach((t) => t.stop()), []);

  async function send(blob: Blob) {
    setSt({ s: "busy" });
    try {
      const r = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": blob.type.split(";")[0] || "audio/webm" }, body: blob });
      const body = await r.json();
      if (!r.ok) { setSt({ s: "error", msg: `${labels.failed} (${body.reason ?? r.status})` }); return; }
      setSt({ s: "draft", d: body as Draft, text: (body as Draft).text });
    } catch {
      setSt({ s: "error", msg: labels.failed });
    }
  }

  async function startRec() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        void send(new Blob(chunks, { type: mr.mimeType || "audio/webm" }));
      };
      rec.current = mr;
      mr.start();
      setSecs(0);
      setSt({ s: "rec", started: Date.now() });
    } catch {
      setSt({ s: "error", msg: labels.noMic });
    }
  }

  async function confirm() {
    if (st.s !== "draft") return;
    const edited = st.text.trim() !== st.d.text.trim();
    const r = await fetch("/api/voice/confirm", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript_id: st.d.transcript_id, edited }),
    });
    if (!r.ok) { setSt({ s: "error", msg: labels.failed }); return; }
    onUse(st.text.trim());
    setSt({ s: "idle" });
  }

  return (
    <div className="stack" style={{ gap: 8 }} data-testid="voice">
      <div className="voice-row">
        {st.s === "rec" ? (
          <button type="button" className="btn btn-quiet btn-sm" onClick={() => rec.current?.stop()} data-testid="voice-stop">
            <Square size={14} strokeWidth={1.5} aria-hidden />{labels.stopRecording}
          </button>
        ) : (
          <button type="button" className="btn btn-quiet btn-sm" onClick={startRec} disabled={st.s === "busy"} data-testid="voice-dictate">
            <Mic size={16} strokeWidth={1.5} aria-hidden />{labels.dictate}
          </button>
        )}
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => fileRef.current?.click()} disabled={st.s === "busy" || st.s === "rec"}>
          <FileAudio size={16} strokeWidth={1.5} aria-hidden />{labels.file}
        </button>
        <input ref={fileRef} type="file" accept="audio/*" hidden data-testid="voice-file"
          onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void send(f); }} />
        {st.s === "rec" ? <span className="row section-note" role="status" style={{ gap: 6 }}><span className="rec-dot" aria-hidden />{labels.recording} <span className="mono">{secs} s</span></span> : null}
        {st.s === "busy" ? <span className="section-note" role="status">{labels.transcribing}</span> : null}
        {st.s === "idle" ? <span className="section-note">{labels.warning}</span> : null}
      </div>
      {st.s === "busy" ? <div className="progress-line" aria-hidden /> : null}
      {st.s === "error" ? <p className="notice" role="alert">{st.msg}</p> : null}
      {st.s === "draft" ? (
        <div className="draft" data-testid="voice-draft">
          <div className="draft-head">
            <span>{labels.draft}</span>
            <span className="mono" style={{ fontWeight: 400 }}>
              {labels.language} {st.d.language} · {labels.duration.replace("{s}", st.d.duration_s.toFixed(1)).replace("{p}", st.d.processing_s.toFixed(1))}
            </span>
          </div>
          <textarea className="textarea" rows={2} value={st.text} aria-label={labels.draft}
            onChange={(e) => setSt({ ...st, text: e.target.value })} data-testid="voice-text" />
          <p className="section-note">{labels.draftLead}</p>
          <div className="row" style={{ gap: 8 }}>
            <button type="button" className="btn btn-sm" onClick={confirm} disabled={st.text.trim().length < 2} data-testid="voice-use">
              <Check size={16} strokeWidth={1.5} aria-hidden />{labels.use}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSt({ s: "idle" })}>
              <X size={16} strokeWidth={1.5} aria-hidden />{labels.discard}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
