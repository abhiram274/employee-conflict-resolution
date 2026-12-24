import React, { useState, useEffect } from 'react';
import { fetchHealth } from '../services/api';
import { CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';

export default function StatusPill() {
  const [status, setStatus] = useState('checking'); // 'ok', 'error', 'checking'
  const [dbConnected, setDbConnected] = useState(false);
  const [lastChecked, setLastChecked] = useState(null);

  const checkStatus = async () => {
    try {
      const data = await fetchHealth();
      if (data.status === 'ok' && data.db === true) {
        setStatus('ok');
        setDbConnected(true);
      } else {
        setStatus('degraded');
        setDbConnected(data.db || false);
      }
    } catch (err) {
      setStatus('error');
      setDbConnected(false);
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
    <div className="flex items-center space-x-2 text-xs">
      <div 
        onClick={checkStatus}
        title={`Click to recheck. Last checked: ${lastChecked || 'just now'}`}
        className="cursor-pointer flex items-center px-3 py-1.5 rounded-full font-medium transition-all shadow-sm border border-ice-silver-dark/40 bg-white/90 text-deep-aubergine hover:border-marigold"
      >
        {status === 'ok' && (
          <>
            <span className="relative flex h-2.5 w-2.5 mr-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500"></span>
            </span>
            <span className="font-semibold text-deep-aubergine">System Online</span>
            <span className="ml-1.5 text-deep-aubergine/70 text-[10px] bg-ice-silver px-1.5 py-0.5 rounded">DB connected</span>
          </>
        )}

        {status === 'degraded' && (
          <>
            <span className="h-2.5 w-2.5 rounded-full bg-marigold mr-2 animate-pulse"></span>
            <span className="text-deep-aubergine font-semibold">DB Reconnecting</span>
          </>
        )}

        {status === 'error' && (
          <>
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500 mr-2"></span>
            <span className="text-rose-700 font-semibold">Offline</span>
          </>
        )}

        {status === 'checking' && (
          <>
            <RefreshCw className="w-3 h-3 text-deep-aubergine/60 mr-1.5 animate-spin" />
            <span className="text-deep-aubergine/70">Connecting...</span>
          </>
        )}
      </div>
    </div>
  );
}
