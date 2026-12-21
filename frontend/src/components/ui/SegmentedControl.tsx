export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  description?: string;
  ariaLabel?: string;
  disabled?: boolean;
}

export interface SegmentedControlProps<T extends string> {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
  compact?: boolean;
  block?: boolean;
  disabled?: boolean;
  className?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  compact = false,
  block = false,
  disabled = false,
  className = "",
}: SegmentedControlProps<T>) {
  const classes = [
    "mws-segmented",
    compact ? "mws-segmented--compact" : "",
    block ? "mws-segmented--block" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} role="group" aria-label={ariaLabel}>
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            className={`mws-segmented-item ${active ? "is-active" : ""}`}
            aria-pressed={active}
            aria-label={opt.ariaLabel}
            disabled={disabled || opt.disabled}
            onClick={() => onChange(opt.value)}
          >
            <span className="mws-segmented-label">{opt.label}</span>
            {opt.description && <span className="mws-segmented-desc">{opt.description}</span>}
          </button>
        );
      })}
    </div>
  );
}
