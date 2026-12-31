import React from 'react';
import ResolveLogo from './ResolveLogo';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-warm-cream flex items-center justify-center p-6">
          <div className="max-w-md w-full soft-card rounded-3xl p-8 text-center space-y-4 shadow-soft-lg">
            <div className="flex justify-center">
              <ResolveLogo size={38} />
            </div>
            <h1 className="text-xl font-extrabold text-espresso">Something went wrong</h1>
            <p className="text-xs text-espresso-soft leading-relaxed">
              We encountered an unexpected display issue. Please reload the page to continue safely.
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-6 py-2.5 rounded-full bg-gradient-to-r from-[#8A63E2] to-[#7448D6] text-white text-xs font-bold shadow-soft"
            >
              Reload Page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
