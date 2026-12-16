"use client";
import { useState } from "react";

export interface ViewerLabels { layers: string; leftLung: string; rightLung: string; opacity: string; loading: string; L: string; R: string }

/** Radiographie + contours SEG du modele (segment 1 : poumon gauche du patient, segment 2 : droit). */
export function ImagingViewer({ sid, hasSeg, labels, alt, children }: { sid: string; hasSeg: boolean; labels: ViewerLabels; alt: string; children?: React.ReactNode }) {
  const [show, setShow] = useState({ 1: true, 2: true } as Record<1 | 2, boolean>);
  const [opacity, setOpacity] = useState(45);
  const [loaded, setLoaded] = useState(false);
  const layers = [
    { n: 1 as const, label: labels.leftLung, color: "var(--lung-left)" },
    { n: 2 as const, label: labels.rightLung, color: "var(--lung-right)" },
  ];
  return (
    <div className="viewer">
      <div className="viewer-stage" data-testid="viewer-stage">
        {!loaded ? <div className="wait">{labels.loading}</div> : null}
        <img src={`/api/imaging/${sid}/image`} alt={alt} onLoad={() => setLoaded(true)} />
        {hasSeg ? layers.map(({ n, color }) => (
          <div key={n} className="mask" data-testid={`mask-${n}`} aria-hidden style={{
            backgroundColor: color, opacity: show[n] ? opacity / 100 : 0,
            WebkitMaskImage: `url(/api/imaging/${sid}/mask/${n})`, maskImage: `url(/api/imaging/${sid}/mask/${n})`,
          }} />
        )) : null}
        <span className="side side-r" aria-hidden>{labels.R}</span>
        <span className="side side-l" aria-hidden>{labels.L}</span>
      </div>
      <div className="stack">
      {hasSeg ? (
        <div className="card card-pad" role="group" aria-label={labels.layers}>
          <h2 className="section-title" style={{ marginBottom: 8 }}>{labels.layers}</h2>
          {layers.map(({ n, label, color }) => (
            <div key={n} className="layer-toggle">
              <span className="row"><span className="swatch" style={{ background: color }} aria-hidden />{label}</span>
              <label className="switch">
                <input type="checkbox" checked={show[n]} onChange={(e) => setShow({ ...show, [n]: e.target.checked })} aria-label={label} data-testid={`toggle-${n}`} />
                <span />
              </label>
            </div>
          ))}
          <label className="field" style={{ marginTop: 12 }}>
            <span className="label">{labels.opacity} <span className="mono muted">{opacity} %</span></span>
            <input type="range" min={0} max={90} step={5} value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} />
          </label>
        </div>
      ) : null}
      {children}
      </div>
    </div>
  );
}
