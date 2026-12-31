import React, { useState, useEffect } from 'react';
import { fetchHealth } from '../services/api';
import { RefreshCw } from 'lucide-react';

export default function StatusPill() {
  const [status, setStatus] = useState('checking');
  const [lastChecked, setLastChecked] = useState(null);

  const checkStatus = async () => {
    try {
      const data = await fetchHealth();
      if (data.status === 'ok' && data.db === true) {
        setStatus('ok');
      } else {
        setStatus('degraded');
      }
    } catch {
      setStatus('error');
    } finally {
      setLastChecked(new Date().toLocaleTimeString());
    }
  };

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, 15000);
    return () => clearInterval(interval);
  }, []);

  return (
    <button
      type="button"
      onClick={checkStatus}
      title={`System health (last checked: ${lastChecked || 'now'})`}
      className="hidden sm:inline-flex items-center px-2.5 py-1.5 rounded-full text-[11px] font-semibold bg-sage-light/80 text-sage-deep border border-muted-sage/80 hover:border-sage-deep transition-all"
    >
      {status === 'ok' && (
        <>
          <span className="w-2 h-2 rounded-full bg-sage-deep mr-1.5" />
          <span>Online</span>
        </>
      )}
      {status === 'degraded' && (
        <>
          <span className="w-2 h-2 rounded-full bg-peach-accent mr-1.5 animate-pulse" />
          <span className="text-espresso">Syncing</span>
        </>
      )}
      {status === 'error' && (
        <>
          <span className="w-2 h-2 rounded-full bg-rose-500 mr-1.5" />
          <span className="text-rose-800">Offline</span>
        </>
      )}
      {status === 'checking' && (
        <RefreshCw className="w-3 h-3 text-espresso-soft animate-spin" />
      )}
    </button>
  );
}
