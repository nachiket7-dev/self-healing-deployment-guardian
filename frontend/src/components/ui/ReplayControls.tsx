import { useId } from "react";

import { Button } from "./Button";

interface Props {
  /** What the slider moves through. */
  label: string;
  at: number;
  end: number;
  /** The place in it, for the eye and for a screen reader. */
  place: string;
  spoken: string;
  playing: boolean;
  onPlay: () => void;
  onMove: (to: number) => void;
}

/** Play something that is over, stop it, or go to a place in it by hand. */
export function ReplayControls({ label, at, end, place, spoken, playing, onPlay, onMove }: Props) {
  const id = useId();
  return (
    <>
      <Button onClick={onPlay} className="min-w-22">{playing ? "Pause" : at < end ? "Continue" : "Replay"}</Button>
      <div className="flex items-center gap-2 text-sm whitespace-nowrap text-muted max-sm:flex-1">
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          type="range"
          min={0}
          max={end}
          value={at}
          onChange={(e) => onMove(Number(e.target.value))}
          aria-valuetext={spoken}
          className="w-40 accent-accent max-sm:w-24 max-sm:flex-1 pointer-coarse:h-11"
        />
        <span aria-hidden="true" className="num min-w-12 font-outlier text-ink-2">{place}</span>
      </div>
    </>
  );
}
