import { useState, type ReactNode } from "react";
import type { Calibration } from "../types";

export const calibrationLabel: Record<Calibration["calibration"], string> = {
  overconfident: "Overconfident",
  underconfident: "Underconfident",
  calibrated: "Well calibrated",
};

const advice: Record<Calibration["calibration"], string> = {
  overconfident: "You felt surer than your answer showed.",
  underconfident: "Your answer showed more than you gave yourself credit for.",
  calibrated: "Your confidence matched your answer.",
};

export function ConfidenceGate({ children, note, required = false, onLock, onSkip, busy = false }: {
  children?: (confidence: number | null) => ReactNode;
  note?: string;
  required?: boolean;
  busy?: boolean;
  onLock?: (confidence: number) => Promise<boolean> | boolean;
  onSkip?: () => void;
}) {
  const [value, setValue] = useState(50);
  const [touched, setTouched] = useState(false);
  const [locked, setLocked] = useState<{ confidence: number | null } | null>(null);

  if (locked) {
    return (
      <>
        {locked.confidence !== null && <p className="small muted">Confidence locked in at {locked.confidence}%.</p>}
        {children?.(locked.confidence)}
      </>
    );
  }

  const lock = async () => {
    if (onLock && !(await onLock(value))) return;
    setLocked({ confidence: value });
  };

  return (
    <fieldset className="gate">
      <legend className="small"><strong>Before you answer: how confident are you?</strong></legend>
      <div className="row">
        <input type="range" min={0} max={100} step={5} value={value} aria-label="Confidence from 0 to 100 percent"
          onChange={(e) => { setValue(Number(e.target.value)); setTouched(true); }}
          onPointerDown={() => setTouched(true)} />
        <output>{touched ? `${value}%` : "?"}</output>
      </div>
      <div className="row wrap">
        <button type="button" className="btn primary" disabled={!touched || busy} onClick={lock}>Lock it in</button>
        {!required && (
          <button type="button" className="link small" onClick={() => { setLocked({ confidence: null }); onSkip?.(); }}>
            Answer without rating
          </button>
        )}
      </div>
      <p className="muted small">0% is a pure guess, 100% is certain. {note}</p>
    </fieldset>
  );
}

export function Compare({ confidence, accuracy }: { confidence: number; accuracy: number }) {
  return (
    <div className="compare">
      {([["confidence", "Confidence", confidence], ["accuracy", "Accuracy", accuracy]] as const).map(([key, label, v]) => (
        <div key={key} className={key}>
          <span>{label}</span>
          <div className="bar" aria-hidden><span style={{ width: `${v}%` }} /></div>
          <strong>{v}%</strong>
        </div>
      ))}
    </div>
  );
}

export function CalibrationNote({ result }: { result?: Calibration | null }) {
  if (!result) return null;
  return (
    <div className={`note cal cal-${result.calibration}`}>
      <p>
        <span className={`tag cal cal-${result.calibration}`}>{calibrationLabel[result.calibration]}</span>{" "}
        {advice[result.calibration]}
      </p>
      <Compare confidence={result.confidence} accuracy={result.accuracy} />
      {result.revise && (
        <p className="small">Sure but not right can mean a misconception. It's on your <a href="#/confidence">revision list</a>.</p>
      )}
    </div>
  );
}
