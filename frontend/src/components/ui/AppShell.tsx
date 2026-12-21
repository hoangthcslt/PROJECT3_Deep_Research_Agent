import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Search } from "lucide-react";
import { Icon } from "./Icon";

export interface AppShellProps {
  children: ReactNode;
}

function extractSessionId(pathname: string): string | null {
  const match = pathname.match(/^\/(?:research|report|graph)\/([^/]+)/);
  return match ? match[1] : null;
}

export function AppShell({ children }: AppShellProps) {
  const { pathname } = useLocation();
  const sessionId = extractSessionId(pathname);

  return (
    <div className="mws-shell">
      <header className="mws-topbar">
        <div className="mws-topbar-left">
          <Link to="/" className="mws-brand">
            <span className="mws-brand-mark" aria-hidden="true">
              <Icon icon={Search} size={13} strokeWidth={2} />
            </span>
            <span>Mowsis</span>
          </Link>

          <nav className="mws-nav" aria-label="Điều hướng chính">
            <Link
              to="/"
              className={`mws-nav-link ${pathname === "/" ? "active" : ""}`}
            >
              Nhập đề tài
            </Link>
            {sessionId && (
              <>
                <Link
                  to={`/research/${sessionId}`}
                  className={`mws-nav-link ${pathname.startsWith("/research/") ? "active" : ""}`}
                >
                  Tiến trình
                </Link>
                <Link
                  to={`/report/${sessionId}`}
                  className={`mws-nav-link ${pathname.startsWith("/report/") ? "active" : ""}`}
                >
                  Báo cáo
                </Link>
                <Link
                  to={`/graph/${sessionId}`}
                  className={`mws-nav-link ${pathname.startsWith("/graph/") ? "active" : ""}`}
                >
                  Đồ thị
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <div className="mws-shell-main">{children}</div>
    </div>
  );
}
