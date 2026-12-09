import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode; fallbackTitle?: string };
type State = { error: Error | null };

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("[BTCUSDT dashboard] UI rendering failed", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <main role="alert" className="fatal-error">
          <div className="fatal-error-card">
            <strong>QUANTLAB · ERROR DE INTERFAZ</strong>
            <h1>{this.props.fallbackTitle ?? "No se pudo mostrar esta vista"}</h1>
            <p>La aplicación sigue disponible, pero un componente encontró un error al renderizar.</p>
            <pre>{this.state.error.message}</pre>
            <button onClick={() => this.setState({ error: null })}>Reintentar vista</button>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
