import React, { useEffect, useRef, useState } from 'react';

interface Props {
  label: string;
  value: number | null;
  disabled?: boolean;
  testId?: string;
  onCommit: (value: number) => void;
}

function fmt(value: number | null): string {
  if (value == null || !Number.isFinite(value)) return '';
  return String(Math.round(value * 10) / 10);
}

export const NumField: React.FC<Props> = ({ label, value, disabled, testId, onCommit }) => {
  const [text, setText] = useState(fmt(value));
  const focused = useRef(false);
  useEffect(() => {
    if (!focused.current) setText(fmt(value));
  }, [value]);

  const commit = () => {
    const parsed = Number(text);
    if (text.trim() !== '' && Number.isFinite(parsed)) onCommit(parsed);
    else setText(fmt(value));
  };

  return (
    <label className="opt-num-wrap">
      <span>{label}</span>
      <input
        className="opt-num"
        data-testid={testId}
        disabled={disabled}
        value={text}
        inputMode="decimal"
        onFocus={() => { focused.current = true; }}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => { if (focused.current) commit(); focused.current = false; }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            (e.target as HTMLInputElement).blur();
          } else if (e.key === 'Escape') {
            e.stopPropagation();
            focused.current = false;
            setText(fmt(value));
            (e.target as HTMLInputElement).blur();
          }
        }}
      />
    </label>
  );
};
