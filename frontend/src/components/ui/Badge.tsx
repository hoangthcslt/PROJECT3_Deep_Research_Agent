import type { HTMLAttributes, ReactNode } from "react";
import type { StatusTone } from "../../utils/labels";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: StatusTone;
  pill?: boolean;
  mono?: boolean;
  dot?: boolean;
  pulsing?: boolean;
  children: ReactNode;
}

export function Badge({
  tone = "neutral",
  pill = false,
  mono = false,
  dot = false,
  pulsing = false,
  className = "",
  children,
  ...rest
}: BadgeProps) {
  const classes = [
    "mws-badge",
    `mws-badge--${tone}`,
    pill ? "mws-badge--pill" : "",
    mono ? "mws-badge--mono" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <span className={classes} {...rest}>
      {dot && <span className={`mws-badge-dot ${pulsing ? "is-pulsing" : ""}`} aria-hidden="true" />}
      {children}
    </span>
  );
}
