import type { ReactNode } from "react";

export interface PanelProps {
  title?: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  flush?: boolean;
  className?: string;
  children: ReactNode;
}

export function Panel({
  title,
  subtitle,
  actions,
  flush = false,
  className = "",
  children,
}: PanelProps) {
  return (
    <section className={`mws-panel ${className}`.trim()}>
      {(title || subtitle || actions) && (
        <header className="mws-panel-header">
          <div className="mws-panel-heading">
            {title && <h3 className="mws-panel-title">{title}</h3>}
            {subtitle && <span className="mws-panel-subtitle">{subtitle}</span>}
          </div>
          {actions && <div className="mws-panel-actions">{actions}</div>}
        </header>
      )}
      <div className={`mws-panel-body ${flush ? "mws-panel-body--flush" : ""}`.trim()}>
        {children}
      </div>
    </section>
  );
}
