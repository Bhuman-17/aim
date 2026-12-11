// ErrorBoundary.tsx — Stops one broken component from blanking the whole app.
// Reports the crash through utils/errorReporting.ts (Sentry, off unless VITE_SENTRY_DSN is set).
// Called by: App.tsx (around every page) and, from Day 5, around every chart.
// The FinDoc lesson (v1.4.1): a chart tooltip crash turned the whole screen navy. Never again.

import { Component, type ErrorInfo, type ReactNode } from "react";
import { reportError } from "../../utils/errorReporting";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Component crashed", error, info.componentStack);
    reportError(error); // Sentry when VITE_SENTRY_DSN is set (scrubbed: no user text)
  }

  render() {
    if (this.state.hasError) {
      return (
        this.props.fallback ?? (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            This part couldn't load.{" "}
            <button className="underline" onClick={() => this.setState({ hasError: false })}>
              Try again
            </button>
          </div>
        )
      );
    }
    return this.props.children;
  }
}
