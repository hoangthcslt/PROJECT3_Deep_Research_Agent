import type { LucideIcon, LucideProps } from "lucide-react";

export interface IconProps extends Omit<LucideProps, "ref"> {
  icon: LucideIcon;
  size?: number;
  strokeWidth?: number;
}

/**
 * Standardized Lucide icon wrapper enforcing consistent 1.65 stroke width
 * and accessible decorative defaults (`aria-hidden="true"` unless labelled).
 */
export function Icon({
  icon: LucideComponent,
  size = 16,
  strokeWidth = 1.65,
  "aria-label": ariaLabel,
  ...rest
}: IconProps) {
  return (
    <LucideComponent
      size={size}
      strokeWidth={strokeWidth}
      aria-hidden={ariaLabel ? undefined : true}
      aria-label={ariaLabel}
      {...rest}
    />
  );
}
