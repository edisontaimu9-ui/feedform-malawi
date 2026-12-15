import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  failed: boolean;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("UI error", error, info.componentStack);
  }

  render() {
    if (this.state.failed) {
      return (
        <div role="alert" className="alert" style={{ margin: "2rem" }}>
          <h1>Something went wrong</h1>
          <p>Reload the page. If the problem continues, report it with the time it happened.</p>
        </div>
      );
    }
    return this.props.children;
  }
}
