import React, { useEffect, useState } from 'react';
import { fetchTickets, fetchTicketDetail } from '../services/api';
import { FileText, Clock, RefreshCw, ShieldCheck } from 'lucide-react';
import { getClassificationMeta } from '../utils/classification';

export default function MyTicketsView({ currentUser }) {
  const [tickets, setTickets] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState(null);

  const loadMine = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTickets('all');
      setTickets(data.tickets || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMine();
  }, [currentUser.id]);

  const inspectTicket = async (id) => {
    setLoadingDetail(true);
    setError(null);
    try {
      const d = await fetchTicketDetail(id);
      setSelected(d);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingDetail(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto p-4 sm:p-6 space-y-4">
      <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/50 shadow-sm flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-deep-aubergine flex items-center">
            <FileText className="w-5 h-5 text-marigold mr-2" />
            My Submitted Tickets ({currentUser.name})
          </h2>
          <p className="text-xs text-deep-aubergine/70">
            RBAC scoped strictly to tickets belonging to {currentUser.id}.
          </p>
        </div>
        <button
          onClick={loadMine}
          className="px-3 py-1.5 rounded-lg bg-ice-silver hover:bg-marigold text-xs font-bold text-deep-aubergine flex items-center space-x-1"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 flex items-center justify-between gap-2">
          <span>{error}</span>
          <button
            type="button"
            onClick={loadMine}
            className="px-2.5 py-1 rounded-lg bg-rose-700 text-white font-bold shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-2.5">
          {loading && tickets.length === 0 && (
            <div className="bg-white rounded-xl p-8 text-center text-xs text-deep-aubergine/70 border border-ice-silver-dark/40 animate-pulse">
              Loading your submitted tickets...
            </div>
          )}
          {tickets.map((t) => (
            <button
              key={t.id}
              onClick={() => inspectTicket(t.id)}
              className="w-full text-left bg-white p-4 rounded-xl border border-ice-silver-dark/40 hover:border-marigold shadow-sm space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-bold text-deep-aubergine">{t.id}</span>
                <div className="flex items-center gap-1.5">
                  {t.confidence_classification && (
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${getClassificationMeta(t.confidence_classification).className}`}>
                      {t.confidence_classification}
                    </span>
                  )}
                  <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-ice-silver text-deep-aubergine">
                    {t.status} · {t.severity}
                  </span>
                </div>
              </div>
              <div className="text-xs font-bold text-deep-aubergine">{t.category}</div>
              <div className="text-[11px] text-deep-aubergine/75 line-clamp-2">{t.summary}</div>
            </button>
          ))}
          {tickets.length === 0 && !loading && (
            <div className="bg-white rounded-xl p-8 text-center text-xs text-deep-aubergine/60 border border-ice-silver-dark/40">
              You have no tickets yet. Use Conflict Help Chat to submit a concern.
            </div>
          )}
        </div>

        <div>
          {loadingDetail ? (
            <div className="bg-white rounded-xl p-8 text-center text-xs text-deep-aubergine/70 border border-ice-silver-dark/40 animate-pulse">
              Loading ticket details...
            </div>
          ) : selected ? (
            <div className="bg-white rounded-xl p-5 border border-deep-aubergine shadow-sm space-y-3 text-xs">
              <div className="flex items-center justify-between border-b border-ice-silver-dark/30 pb-2">
                <span className="font-mono font-bold text-deep-aubergine">{selected.id}</span>
                <span className="flex items-center text-[11px] font-semibold text-emerald-700">
                  <ShieldCheck className="w-4 h-4 mr-1" />
                  {selected.status}
                </span>
              </div>
              <p className="text-deep-aubergine/90">{selected.summary}</p>
              <div className="text-[11px] text-deep-aubergine/75">
                <strong>Cited Clauses:</strong> {(selected.cited_clause_refs || []).join(', ') || 'Pending'}
              </div>
              {selected.sla_deadline && (
                <div className="text-[11px] text-deep-aubergine/75">
                  <strong>SLA Deadline:</strong> {new Date(selected.sla_deadline).toLocaleString()}
                </div>
              )}
              {selected.evidence && (
                <div className="p-2.5 rounded-lg bg-ice-silver-light/60 space-y-1 text-[11px]">
                  <div><strong>Dates:</strong> {selected.evidence.dates}</div>
                  <div><strong>Witnesses:</strong> {selected.evidence.witnesses}</div>
                  <div><strong>Written Records:</strong> {selected.evidence.written_records}</div>
                  <div><strong>Desired Outcome:</strong> {selected.evidence.desired_outcome}</div>
                </div>
              )}
              {selected.hr_decisions?.length > 0 ? (
                <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200">
                  <strong>Latest HR Decision:</strong> {selected.hr_decisions[0].decision.toUpperCase()}
                  {selected.hr_decisions[0].notes && ` — ${selected.hr_decisions[0].notes}`}
                </div>
              ) : (
                <div className="p-2.5 rounded-lg bg-ice-silver-light text-deep-aubergine/75 flex items-center">
                  <Clock className="w-3.5 h-3.5 mr-1.5 text-marigold" />
                  Awaiting HR Reviewer decision.
                </div>
              )}
            </div>
          ) : (
            <div className="bg-white rounded-xl p-8 text-center text-xs text-deep-aubergine/60 border border-ice-silver-dark/40">
              Select one of your tickets to view its status.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
