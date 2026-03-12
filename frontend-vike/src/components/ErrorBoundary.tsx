import React, { Component } from "react";
import { Sentry } from "@/lib/sentry";

interface Props {
  fallback?: React.ReactNode;
  children: React.ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

/**
 * ErrorBoundary — catches render errors in child components.
 * Shows a friendly fallback with retry instead of crashing the whole UI.
 */
export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error("[ErrorBoundary] Caught render error:", error, errorInfo.componentStack);
    Sentry.captureException(error, { extra: { componentStack: errorInfo.componentStack } });
  }

  private handleRetry = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) return this.props.fallback;
      return (
        <div className="rx-error-boundary">
          <span className="rx-error-boundary__icon">!</span>
          <span>Failed to render content</span>
          <button
            className="rx-error-boundary__retry"
            onClick={this.handleRetry}
            style={{
              marginLeft: 8,
              padding: "2px 8px",
              fontSize: "12px",
              cursor: "pointer",
              background: "transparent",
              border: "1px solid currentColor",
              borderRadius: 4,
              color: "inherit",
            }}
          >
            Retry
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
