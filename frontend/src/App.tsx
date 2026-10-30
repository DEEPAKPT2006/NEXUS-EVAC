import React, { useState, useEffect, Component, ErrorInfo, ReactNode } from 'react';
import { CommandWorkbenchView } from './views/CommandWorkbenchView';
import { CitizenMobilePWAView } from './views/CitizenMobilePWAView';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('NEXUS-EVAC UI Exception caught by boundary:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="w-full h-full min-h-screen bg-[#F0F7FF] text-[#0F172A] flex flex-col items-center justify-center p-6 font-mono">
          <div className="max-w-xl w-full bg-white border border-[#D9E8F5] rounded-2xl p-6 shadow-sky-lg">
            <div className="flex items-center gap-3 text-[#DC2626] mb-3 font-bold text-base">
              <span>⚠️ NEXUS-EVAC NOTICE</span>
            </div>
            <p className="text-xs text-[#334155] mb-4">
              An unexpected render exception was caught. The system has prevented an unhandled app crash.
            </p>
            <div className="bg-[#F0F7FF] rounded-xl p-3.5 text-xs text-[#DC2626] font-mono mb-5 overflow-x-auto border border-[#D9E8F5]">
              {this.state.error?.message || 'Unknown render error'}
            </div>
            <button
              onClick={() => {
                this.setState({ hasError: false, error: null });
                window.location.reload();
              }}
              className="px-4 py-2 bg-[#0284C7] hover:bg-[#0369A1] text-white rounded-lg font-bold text-xs transition shadow-sm"
            >
              🔄 Reload Dashboard
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

type Route = 'command' | 'citizen';

export const App: React.FC = () => {
  const [currentRoute, setCurrentRoute] = useState<Route>(() => {
    const path = window.location.pathname.toLowerCase();
    const hash = window.location.hash.toLowerCase();
    if (path.includes('citizen') || hash.includes('citizen')) {
      return 'citizen';
    }
    return 'command';
  });

  useEffect(() => {
    const handleLocationChange = () => {
      const path = window.location.pathname.toLowerCase();
      const hash = window.location.hash.toLowerCase();
      if (path.includes('citizen') || hash.includes('citizen')) {
        setCurrentRoute('citizen');
      } else {
        setCurrentRoute('command');
      }
    };

    window.addEventListener('popstate', handleLocationChange);
    window.addEventListener('hashchange', handleLocationChange);

    return () => {
      window.removeEventListener('popstate', handleLocationChange);
      window.removeEventListener('hashchange', handleLocationChange);
    };
  }, []);

  return (
    <ErrorBoundary>
      <div className="w-full h-full min-h-screen bg-[#F0F7FF] text-[#0F172A] font-sans selection:bg-[#BAE6FD] selection:text-[#0C4A6E]">
        {currentRoute === 'citizen' ? (
          <CitizenMobilePWAView />
        ) : (
          <CommandWorkbenchView />
        )}
      </div>
    </ErrorBoundary>
  );
};

export default App;
