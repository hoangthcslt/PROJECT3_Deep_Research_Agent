import type { ReactNode } from "react";
import { Badge } from "./Badge";

export interface SheetProps {
  dialogAriaLabel: string;
  stepIndicator: string;
  title: string;
  subtitle?: string;
  headerMeta?: ReactNode;
  toolbar?: ReactNode;
  footerMeta?: ReactNode;
  footerActions: ReactNode;
  flushBody?: boolean;
  className?: string;
  children: ReactNode;
}

/**
 * Shared near-fullscreen approval sheet used across all 3 HITL checkpoints.
 * Guarantees consistent header indicator, single scrollable body (no nested scroll),
 * and sticky footer with predictable action placement.
 */
export function Sheet({
  dialogAriaLabel,
  stepIndicator,
  title,
  subtitle,
  headerMeta,
  toolbar,
  footerMeta,
  footerActions,
  flushBody = false,
  className = "",
  children,
}: SheetProps) {
  return (
    <div
      className="mws-sheet-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={dialogAriaLabel}
    >
      <div className={`mws-sheet ${className}`.trim()}>
        <header className="mws-sheet-header">
          <div className="mws-sheet-top-row">
            <Badge tone="accent" pill>
              {stepIndicator}
            </Badge>
            {headerMeta}
          </div>
          <h2 className="mws-sheet-title">{title}</h2>
          {subtitle && <p className="mws-sheet-subtitle">{subtitle}</p>}
        </header>

        {toolbar && <div className="mws-sheet-toolbar">{toolbar}</div>}

        <div className={`mws-sheet-body ${flushBody ? "mws-sheet-body--flush" : ""}`.trim()}>
          {children}
        </div>

        <footer className="mws-sheet-footer">
          {footerMeta && <div className="mws-sheet-footer-meta">{footerMeta}</div>}
          <div className="mws-sheet-footer-actions">{footerActions}</div>
        </footer>
      </div>
    </div>
  );
}
