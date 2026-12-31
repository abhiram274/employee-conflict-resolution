import React, { useEffect, useState } from 'react';
import {
  fetchTickets,
  fetchTicketDetail,
  submitHRDecision,
  resolveTicket,
  executeTicketAction,
  downloadEvidenceFile,
  triggerEscalationSweep,
  fetchHumanReviewRequests,
  acknowledgeHumanReviewRequest
} from '../services/api';
import { getClassificationMeta, classifyScoreFallback } from '../utils/classification';
import {
  Clock,
  ShieldCheck,
  AlertTriangle,
  AlertOctagon,
  CheckCircle2,
  XCircle,
  Edit3,
  BookOpen,
  MessageSquareQuote,
  ClipboardList,
  GitBranch,
  Layers,
  Scale,
  RefreshCw,
  Check,
  Download,
  Play,
  History
} from 'lucide-react';

function formatCountdown(seconds) {
  if (seconds == null) return 'N/A';
  const overdue = seconds < 0;
  const abs = Math.abs(seconds);
  const hrs = Math.floor(abs / 3600);
  const mins = Math.floor((abs % 3600) / 60);
  const secs = abs % 60;
  const label = `${hrs}h ${String(mins).padStart(2, '0')}m ${String(secs).padStart(2, '0')}s`;
  return overdue ? `OVERDUE ${label}` : `${label} left`;
}

function getSlaChipStyle(remainingSec, status, isEscalated = false) {
  if (status === 'resolved' || status === 'closed') {
    return 'bg-emerald-100 text-emerald-800 border-emerald-300';
  }
  if (isEscalated || remainingSec <= 3600) {
    return 'bg-rose-700 text-white border-rose-800';
  }
  if (remainingSec <= 4 * 3600) {
    return 'bg-amber-500 text-deep-aubergine border-amber-600';
  }
  return 'bg-emerald-600 text-white border-emerald-700';
}

function severityBadge(sev) {
  if (sev === 'severe') return 'bg-rose-700 text-white';
  if (sev === 'moderate') return 'bg-amber-600 text-white';
  return 'bg-emerald-700 text-white';
}

export default function HRReviewQueue() {
  const [queueFilter, setQueueFilter] = useState('pending');
  const [tickets, setTickets] = useState([]);
  const [appeals, setAppeals] = useState([]);
  const [appealNotes, setAppealNotes] = useState({});
  const [loadingAppeals, setLoadingAppeals] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loadingList, setLoadingList] = useState(false);
  const [queueError, setQueueError] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [nowTick, setNowTick] = useState(Date.now());

  // Decision controls state
  const [decisionNotes, setDecisionNotes] = useState('');
  const [modifyMode, setModifyMode] = useState(false);
  const [editedPath, setEditedPath] = useState('Neutral Mediation');
  const [editedRationale, setEditedRationale] = useState('');
  const [editedActions, setEditedActions] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    const timer = setInterval(() => setNowTick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const loadQueue = async (filter = queueFilter, preserveSelection = true) => {
    setLoadingList(true);
    setQueueError(null);
    try {
      const data = await fetchTickets(filter);
      const list = data.tickets || [];
      setTickets(list);
      if (list.length > 0 && (!preserveSelection || !list.some((t) => t.id === selectedId))) {
        setSelectedId(list[0].id);
      } else if (list.length === 0) {
        setSelectedId(null);
        setDetail(null);
      }
    } catch (err) {
      setQueueError(err.message || 'Unable to load HR review queue.');
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setLoadingList(false);
    }
  };

  const loadAppeals = async () => {
    setLoadingAppeals(true);
    setQueueError(null);
    try {
      const data = await fetchHumanReviewRequests();
      setAppeals(data.requests || []);
    } catch (err) {
      setQueueError(err.message || 'Unable to load human review requests.');
    } finally {
      setLoadingAppeals(false);
    }
  };

  useEffect(() => {
    if (queueFilter === 'appeals') {
      loadAppeals();
    } else {
      loadQueue(queueFilter, false);
    }
  }, [queueFilter]);

  const loadDetail = async (ticketId) => {
    if (!ticketId) return;
    setLoadingDetail(true);
    setFeedback(null);
    setModifyMode(false);
    try {
      const data = await fetchTicketDetail(ticketId);
      setDetail(data);
      const rec = data.recommendation || {};
      const existingMod = rec.modified_recommendation;
      setEditedPath(existingMod?.suggested_path || rec.suggested_path || 'Neutral Mediation');
      setEditedRationale(existingMod?.rationale || rec.path_rationale || '');
      setEditedActions(
        (existingMod?.action_items || rec.action_items || []).join('\n')
      );
      setDecisionNotes('');
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    if (selectedId) {
      loadDetail(selectedId);
    }
  }, [selectedId]);

  const handleDecision = async (decisionType) => {
    if (!detail) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      const modPayload =
        decisionType === 'modify'
          ? {
              suggested_path: editedPath,
              rationale: editedRationale,
              action_items: editedActions
                .split('\n')
                .map((s) => s.trim())
                .filter(Boolean)
            }
          : null;

      await submitHRDecision(detail.id, decisionType, decisionNotes, modPayload);
      setModifyMode(false);
      setFeedback({
        type: 'success',
        text: `HR decision '${decisionType.toUpperCase()}' saved successfully.`
      });
      await loadDetail(detail.id);
      await loadQueue(queueFilter, true);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setActionLoading(false);
    }
  };

  const handleResolve = async () => {
    if (!detail) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await resolveTicket(detail.id, decisionNotes || 'Resolved following HR decision');
      setFeedback({
        type: 'success',
        text: `Ticket ${detail.id} transitioned to 'resolved'.`
      });
      await loadDetail(detail.id);
      await loadQueue(queueFilter, true);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setActionLoading(false);
    }
  };

  const handleDownstreamAction = async () => {
    if (!detail) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      const effectivePath =
        detail.recommendation?.modified_recommendation?.suggested_path ||
        detail.recommendation?.suggested_path ||
        'HR Review Action';
      const res = await executeTicketAction(
        detail.id,
        `dispatch_${effectivePath.toLowerCase().replace(/\s+/g, '_')}`,
        decisionNotes || `Dispatched downstream workflow for '${effectivePath}'`
      );
      setFeedback({
        type: 'success',
        text: `Downstream action '${res.action}' executed (audit event ${res.event_id.slice(0, 8)}).`
      });
      await loadDetail(detail.id);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setActionLoading(false);
    }
  };

  const getLiveRemaining = (slaDeadlineIso) => {
    if (!slaDeadlineIso) return 0;
    return Math.floor((new Date(slaDeadlineIso).getTime() - nowTick) / 1000);
  };

  const hasApprovableDecision = (detail?.hr_decisions || []).some(
    (d) => d.decision === 'approve' || d.decision === 'modify'
  );

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* LEFT COLUMN: Pending Queue Sorted by Severity then Age */}
      <div className="lg:col-span-4 space-y-3">
        <div className="bg-white rounded-2xl p-4 border border-ice-silver-dark/50 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-deep-aubergine">HR Review Queue</h2>
              <p className="text-[11px] text-deep-aubergine/70">
                Escalated pinned first · sorted by severity, then age
              </p>
            </div>
            <div className="flex items-center space-x-1">
              <button
                onClick={async () => {
                  try {
                    const res = await triggerEscalationSweep();
                    await loadQueue(queueFilter, true);
                    if (selectedId) await loadDetail(selectedId);
                    setFeedback({
                      type: 'success',
                      text: `SLA sweep checked ${res.checked} breached ticket(s), escalated ${res.escalated_ids.length}.`
                    });
                  } catch (err) {
                    setFeedback({ type: 'error', text: err.message });
                  }
                }}
                className="px-2 py-1 rounded-lg bg-ice-silver hover:bg-marigold text-[10px] font-bold text-deep-aubergine"
                title="Run SLA escalation check now"
              >
                SLA Sweep
              </button>
              <button
                onClick={() => loadQueue(queueFilter, true)}
                className="p-1.5 rounded-lg hover:bg-ice-silver text-deep-aubergine"
                title="Refresh queue"
              >
                <RefreshCw className={`w-4 h-4 ${loadingList ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          <div className="flex gap-1.5 mb-3">
            <button
              onClick={() => setQueueFilter('pending')}
              className={`flex-1 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                queueFilter === 'pending'
                  ? 'bg-deep-aubergine text-marigold'
                  : 'bg-ice-silver text-deep-aubergine/80 hover:bg-ice-silver-dark/50'
              }`}
            >
              Pending
            </button>
            <button
              onClick={() => setQueueFilter('all')}
              className={`flex-1 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                queueFilter === 'all'
                  ? 'bg-deep-aubergine text-marigold'
                  : 'bg-ice-silver text-deep-aubergine/80 hover:bg-ice-silver-dark/50'
              }`}
            >
              All Cases
            </button>
            <button
              onClick={() => setQueueFilter('appeals')}
              className={`flex-1 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                queueFilter === 'appeals'
                  ? 'bg-deep-aubergine text-marigold'
                  : 'bg-ice-silver text-deep-aubergine/80 hover:bg-ice-silver-dark/50'
              }`}
            >
              Appeals
            </button>
          </div>

          {queueFilter === 'appeals' ? (
            <div className="space-y-2.5 max-h-[calc(100vh-16rem)] overflow-y-auto pr-1">
              {loadingAppeals && (
                <div className="text-center py-8 text-xs text-deep-aubergine/70 animate-pulse">
                  Loading appeal requests...
                </div>
              )}
              {!loadingAppeals && appeals.length === 0 && (
                <div className="text-center py-8 text-xs text-deep-aubergine/60">
                  No employee human-review appeals logged yet.
                </div>
              )}
              {appeals.map((req) => (
                <div
                  key={req.id}
                  className="p-3.5 rounded-xl border border-ice-silver-dark/50 bg-ice-silver-light/60 space-y-2 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-deep-aubergine">
                      {req.employee_name} ({req.department})
                    </span>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase ${
                        req.status === 'acknowledged'
                          ? 'bg-emerald-100 text-emerald-800 border border-emerald-300'
                          : 'bg-marigold text-deep-aubergine'
                      }`}
                    >
                      {req.status}
                    </span>
                  </div>
                  <p className="text-[11px] text-deep-aubergine/85">{req.reason}</p>
                  <div className="text-[10px] font-mono text-deep-aubergine/60">
                    Conv: {req.conversation_id ? req.conversation_id.slice(0, 8) : 'N/A'} ·{' '}
                    {req.created_at ? new Date(req.created_at).toLocaleString() : ''}
                  </div>
                  {req.status === 'acknowledged' ? (
                    <div className="text-[11px] p-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900">
                      <strong>Acknowledged by {req.acknowledged_by}:</strong>{' '}
                      {req.acknowledgement_notes || 'Reviewed by HR.'}
                    </div>
                  ) : (
                    <div className="space-y-1.5 pt-1">
                      <input
                        type="text"
                        placeholder="Optional HR review note..."
                        value={appealNotes[req.id] || ''}
                        onChange={(e) =>
                          setAppealNotes((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        className="w-full px-2.5 py-1.5 rounded-lg border border-ice-silver-dark bg-white text-[11px]"
                      />
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await acknowledgeHumanReviewRequest(req.id, appealNotes[req.id] || '');
                            setFeedback({
                              type: 'success',
                              text: `Acknowledged appeal from ${req.employee_name}.`
                            });
                            await loadAppeals();
                          } catch (err) {
                            setFeedback({ type: 'error', text: err.message });
                          }
                        }}
                        className="w-full py-1.5 rounded-lg bg-deep-aubergine text-marigold font-bold text-[11px] hover:bg-aubergine-light"
                      >
                        Acknowledge Review Request
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
          <div className="space-y-2.5 max-h-[calc(100vh-16rem)] overflow-y-auto pr-1">
            {loadingList && tickets.length === 0 && (
              <div className="text-center py-8 text-xs text-deep-aubergine/70 animate-pulse">
                Loading HR review queue...
              </div>
            )}

            {!loadingList && queueError && tickets.length === 0 && (
              <div className="p-4 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 space-y-2 text-center">
                <div>{queueError}</div>
                <button
                  type="button"
                  onClick={() => loadQueue(queueFilter, false)}
                  className="px-3 py-1 rounded-lg bg-rose-700 text-white font-bold"
                >
                  Retry Queue
                </button>
              </div>
            )}

            {[...tickets]
              .sort((a, b) => Number(Boolean(b.is_escalated)) - Number(Boolean(a.is_escalated)))
              .map((t) => {
              const liveRem = getLiveRemaining(t.sla_deadline);
              const isSelected = t.id === selectedId;
              const isEsc = Boolean(t.is_escalated);
              return (
                <button
                  key={t.id}
                  onClick={() => setSelectedId(t.id)}
                  className={`w-full text-left p-3.5 rounded-xl border transition-all ${
                    isEsc
                      ? isSelected
                        ? 'bg-rose-50 border-rose-700 border-l-4 shadow-md ring-2 ring-rose-500'
                        : 'bg-rose-50/80 border-rose-400 border-l-4 hover:border-rose-700'
                      : isSelected
                      ? 'bg-marigold-light/60 border-deep-aubergine shadow-md ring-2 ring-marigold'
                      : 'bg-ice-silver-light/60 border-ice-silver-dark/40 hover:border-marigold'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-xs font-bold text-deep-aubergine">{t.id}</span>
                      {isEsc && (
                        <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-rose-700 text-white text-[9px] font-extrabold uppercase tracking-wider">
                          <AlertOctagon className="w-2.5 h-2.5 mr-0.5" />
                          Escalated
                        </span>
                      )}
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${severityBadge(t.severity)}`}>
                      {t.severity}
                    </span>
                  </div>
                  <div className="text-xs font-semibold text-deep-aubergine truncate mb-1">
                    {t.category}
                  </div>
                  <div className="text-[11px] text-deep-aubergine/75 mb-2">
                    {t.employee_name} · {t.department}
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white border border-ice-silver-dark/40 text-deep-aubergine">
                      {t.status}
                    </span>
                    <div className="flex items-center gap-1">
                      {t.confidence_classification && (
                        <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded border ${getClassificationMeta(t.confidence_classification).className}`}>
                          {t.confidence_classification}
                        </span>
                      )}
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border flex items-center ${getSlaChipStyle(liveRem, t.status, isEsc)}`}>
                        <Clock className="w-3 h-3 mr-1" />
                        {t.status === 'resolved' || t.status === 'closed'
                          ? t.status.toUpperCase()
                          : formatCountdown(liveRem)}
                      </span>
                    </div>
                  </div>
                </button>
              );
            })}

            {tickets.length === 0 && !loadingList && !queueError && (
              <div className="text-center py-8 text-xs text-deep-aubergine/60">
                No tickets in this queue.
              </div>
            )}
          </div>
          )}
        </div>
      </div>

      {/* RIGHT COLUMN: Thoughtful Ordered Case Detail View (Reasoning BEFORE Conclusion) */}
      <div className="lg:col-span-8 lg:max-h-[calc(100vh-7rem)] lg:overflow-y-auto lg:pr-2">
        {loadingDetail && (
          <div className="bg-white rounded-2xl p-8 border border-ice-silver-dark/40 text-center text-xs text-deep-aubergine/70">
            Loading case file...
          </div>
        )}

        {!loadingDetail && !detail && (
          <div className="bg-white rounded-2xl p-10 border border-ice-silver-dark/40 text-center text-xs text-deep-aubergine/60">
            Select a ticket from the queue to review its full evidence and reasoning.
          </div>
        )}

        {!loadingDetail && detail && (
          <div className="space-y-4">
            {/* Case Header */}
            <div className="bg-deep-aubergine text-white rounded-2xl p-5 shadow-md flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center space-x-2">
                  <span className="font-mono text-sm font-bold text-marigold">{detail.id}</span>
                  {detail.is_escalated && (
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-extrabold uppercase">
                      <AlertOctagon className="w-3 h-3 mr-1" />
                      SLA Escalated
                    </span>
                  )}
                  <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${severityBadge(detail.severity)}`}>
                    {detail.severity}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-white/15 text-white">
                    {detail.status}
                  </span>
                </div>
                <h2 className="text-base font-bold mt-1">{detail.category}</h2>
                <p className="text-xs text-ice-silver/80">
                  Filed by {detail.employee_name} ({detail.department}) · Policy Version: {detail.cited_clauses?.[0]?.policy_version_label || detail.policy_version_id}
                </p>
              </div>

              <div className={`px-3 py-1.5 rounded-xl border text-xs font-bold flex items-center ${getSlaChipStyle(getLiveRemaining(detail.sla_deadline), detail.status, detail.is_escalated)}`}>
                <Clock className="w-4 h-4 mr-1.5" />
                {detail.status === 'resolved' || detail.status === 'closed'
                  ? `Status: ${detail.status.toUpperCase()}`
                  : `SLA: ${formatCountdown(getLiveRemaining(detail.sla_deadline))}`}
              </div>
            </div>

            {feedback && (
              <div
                className={`p-3.5 rounded-xl border text-xs font-semibold flex items-center space-x-2 ${
                  feedback.type === 'error'
                    ? 'bg-rose-50 border-rose-300 text-rose-900'
                    : 'bg-emerald-50 border-emerald-300 text-emerald-900'
                }`}
              >
                {feedback.type === 'error' ? (
                  <AlertTriangle className="w-4 h-4 text-rose-700 shrink-0" />
                ) : (
                  <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
                )}
                <span>{feedback.text}</span>
              </div>
            )}

            {/* 1. EMPLOYEE'S OWN WORDS */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-2.5 flex items-center">
                <MessageSquareQuote className="w-4 h-4 text-marigold mr-2" />
                1. Employee&apos;s Own Words
              </h3>
              <div className="space-y-2">
                {(detail.employee_words?.statements || []).map((stmt, idx) => (
                  <blockquote
                    key={idx}
                    className="bg-ice-silver-light/70 border-l-4 border-deep-aubergine p-3 rounded-r-lg text-xs text-deep-aubergine leading-relaxed italic"
                  >
                    &ldquo;{stmt}&rdquo;
                  </blockquote>
                ))}
              </div>
            </section>

            {/* 2. EXTRACTED FACTS */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-3 flex items-center">
                <ClipboardList className="w-4 h-4 text-marigold mr-2" />
                2. Extracted Facts
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="bg-ice-silver-light/50 p-3 rounded-lg">
                  <span className="font-bold text-deep-aubergine/70 block text-[10px] uppercase">What Occurred</span>
                  <span className="text-deep-aubergine">{detail.extracted_facts?.what || 'N/A'}</span>
                </div>
                <div className="bg-ice-silver-light/50 p-3 rounded-lg">
                  <span className="font-bold text-deep-aubergine/70 block text-[10px] uppercase">Who Was Involved</span>
                  <span className="text-deep-aubergine">{detail.extracted_facts?.who || 'N/A'}</span>
                </div>
                <div className="bg-ice-silver-light/50 p-3 rounded-lg">
                  <span className="font-bold text-deep-aubergine/70 block text-[10px] uppercase">When</span>
                  <span className="text-deep-aubergine">{detail.extracted_facts?.when || 'N/A'}</span>
                </div>
                <div className="bg-ice-silver-light/50 p-3 rounded-lg">
                  <span className="font-bold text-deep-aubergine/70 block text-[10px] uppercase">Where</span>
                  <span className="text-deep-aubergine">{detail.extracted_facts?.where || 'N/A'}</span>
                </div>
              </div>
            </section>

            {/* 3. CITED POLICY CLAUSE (FULL TEXT) */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-3 flex items-center">
                <BookOpen className="w-4 h-4 text-marigold mr-2" />
                3. Cited Policy Clause(s) — Full Text
              </h3>
              <div className="space-y-3">
                {(detail.cited_clauses || []).map((c) => {
                  const cCls = c.classification || (c.similarity_score != null ? classifyScoreFallback(c.similarity_score, detail.scoring?.classification_ranges) : null);
                  const cMeta = cCls ? getClassificationMeta(cCls) : null;
                  return (
                    <div key={c.id} className="bg-ice-silver-light/60 border-l-4 border-marigold rounded-r-xl p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-deep-aubergine mb-1.5">
                        <span>Clause {c.clause_ref}: {c.title}</span>
                        <div className="flex items-center gap-1.5">
                          {cMeta && (
                            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${cMeta.className}`}>
                              {cMeta.label} Match{c.similarity_score != null ? ` (${(Number(c.similarity_score) * 100).toFixed(0)}%)` : ''}
                            </span>
                          )}
                          <span className="text-[10px] font-mono bg-deep-aubergine text-marigold px-2 py-0.5 rounded">
                            {c.policy_version_label}
                          </span>
                        </div>
                      </div>
                      <p className="text-deep-aubergine/90 leading-relaxed">{c.content}</p>
                    </div>
                  );
                })}
                {(!detail.cited_clauses || detail.cited_clauses.length === 0) && (
                  <div className="text-xs text-deep-aubergine/60">
                    Cited references: {(detail.cited_clause_refs || []).join(', ') || 'None'}
                  </div>
                )}
              </div>
            </section>

            {/* 4. SEVERITY WITH AGENT'S RATIONALE */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine flex items-center">
                  <Layers className="w-4 h-4 text-marigold mr-2" />
                  4. Severity Assessment &amp; Rationale
                </h3>
                <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${severityBadge(detail.severity_assessment?.severity)}`}>
                  {detail.severity_assessment?.severity}
                </span>
              </div>
              <p className="text-xs text-deep-aubergine/90 leading-relaxed">
                {detail.severity_assessment?.rationale}
              </p>
              {detail.severity_assessment?.aggravating_factors?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
                  <strong>Aggravating Factors:</strong> {detail.severity_assessment.aggravating_factors.join(' · ')}
                </div>
              )}
            </section>

            {/* 5. EVIDENCE */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-3 flex items-center">
                <ShieldCheck className="w-4 h-4 text-marigold mr-2" />
                5. Evidence Checklist
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded-lg bg-ice-silver-light/50">
                  <strong>Dates:</strong> {detail.evidence?.dates || 'Not specified'}
                </div>
                <div className="p-2.5 rounded-lg bg-ice-silver-light/50">
                  <strong>Witnesses:</strong> {detail.evidence?.witnesses || 'None named'}
                </div>
                <div className="p-2.5 rounded-lg bg-ice-silver-light/50">
                  <strong>Written Records:</strong> {detail.evidence?.written_records || 'None mentioned'}
                </div>
                <div className="p-2.5 rounded-lg bg-ice-silver-light/50">
                  <strong>Prior Reports:</strong> {detail.evidence?.prior_reports || 'First report'}
                </div>
                <div className="p-2.5 rounded-lg bg-ice-silver-light/50 sm:col-span-2">
                  <strong>Desired Outcome:</strong> {detail.evidence?.desired_outcome || 'Resolution requested'}
                </div>
                {detail.evidence?.files?.length > 0 && (
                  <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 sm:col-span-2 space-y-1.5">
                    <strong className="block text-[11px]">Attached Evidence Files:</strong>
                    <div className="flex flex-wrap gap-2">
                      {detail.evidence.files.map((f, idx) =>
                        typeof f === 'object' && f.id ? (
                          <button
                            key={f.id}
                            type="button"
                            onClick={() => downloadEvidenceFile(detail.id, f).catch((e) => setFeedback({ type: 'error', text: e.message }))}
                            className="inline-flex items-center px-2.5 py-1 rounded bg-white border border-emerald-300 text-emerald-900 font-mono text-[11px] hover:bg-emerald-100"
                          >
                            <Download className="w-3 h-3 mr-1" />
                            {f.original_name} ({Math.max(1, Math.round((f.size_bytes || 0) / 1024))} KB)
                          </button>
                        ) : (
                          <span key={idx} className="font-mono text-[11px] bg-white px-2 py-0.5 rounded border border-emerald-200">
                            {String(f)}
                          </span>
                        )
                      )}
                    </div>
                  </div>
                )}
              </div>
            </section>

            {/* 6. LINKED PRIOR CASES */}
            <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm space-y-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine flex items-center">
                <GitBranch className="w-4 h-4 text-marigold mr-2" />
                6. Linked Prior Cases
              </h3>
              {detail.patterns_detected?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-900 font-medium">
                  <strong>Pattern Alert:</strong> {detail.patterns_detected.join(' | ')}
                </div>
              )}
              <div className="space-y-2">
                {(detail.linked_prior_cases || []).map((sc) => {
                  const scCls = sc.classification || classifyScoreFallback(sc.similarity_score, detail.scoring?.classification_ranges);
                  const scMeta = getClassificationMeta(scCls);
                  return (
                    <div key={sc.ticket_id} className="flex items-center justify-between p-2.5 rounded-lg bg-ice-silver-light/60 text-xs">
                      <div>
                        <span className="font-bold text-deep-aubergine">{sc.ticket_id}</span>{' '}
                        <span className="text-deep-aubergine/70">({sc.department} · {sc.severity} · {sc.status})</span>
                        <div className="text-[11px] text-deep-aubergine/80 mt-0.5">{sc.summary}</div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0 ml-2">
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${scMeta.className}`}>
                          {scMeta.label}
                        </span>
                        <span className="font-mono text-[10px] bg-deep-aubergine text-marigold px-2 py-0.5 rounded">
                          {Math.round((sc.similarity_score || 0) * 100)}%
                        </span>
                      </div>
                    </div>
                  );
                })}
                {(!detail.linked_prior_cases || detail.linked_prior_cases.length === 0) && (
                  <div className="text-xs text-deep-aubergine/60">No prior cases above similarity threshold.</div>
                )}
              </div>
            </section>

            {/* 7. CONCLUSION / AI RECOMMENDATION & HUMAN GATE CONTROLS */}
            <section className="bg-white rounded-2xl p-5 border-2 border-deep-aubergine shadow-md space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ice-silver-dark/40 pb-3">
                <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine flex items-center">
                  <Scale className="w-4 h-4 text-marigold mr-2" />
                  7. Recommended Resolution &amp; HR Decision
                </h3>
                <span className="text-[10px] font-bold bg-marigold text-deep-aubergine px-2.5 py-0.5 rounded-full">
                  {detail.recommendation?.path_label || 'RECOMMENDATION ONLY - REQUIRES HR APPROVAL'}
                </span>
              </div>

              <div className="bg-ice-silver-light/70 p-3.5 rounded-xl text-xs space-y-1.5">
                <div>
                  <strong>Suggested Pathway: </strong>
                  <span className="font-bold text-deep-aubergine">
                    {detail.recommendation?.modified_recommendation?.suggested_path || detail.recommendation?.suggested_path}
                  </span>
                  {detail.recommendation?.modified_recommendation && (
                    <span className="ml-2 text-[10px] bg-marigold/30 px-2 py-0.5 rounded font-semibold">Modified by HR</span>
                  )}
                </div>
                {(detail.recommendation?.modified_recommendation?.rationale || detail.recommendation?.path_rationale) && (
                  <p className="text-deep-aubergine/85">
                    <strong>Pathway Rationale: </strong>
                    {detail.recommendation?.modified_recommendation?.rationale || detail.recommendation?.path_rationale}
                  </p>
                )}
                {(detail.recommendation?.modified_recommendation?.action_items || detail.recommendation?.action_items)?.length > 0 && (
                  <div>
                    <strong>Recommended Actions:</strong>
                    <ul className="list-disc pl-5 mt-1 space-y-0.5">
                      {(detail.recommendation?.modified_recommendation?.action_items || detail.recommendation?.action_items).map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Recorded HR Decisions History */}
              {detail.hr_decisions?.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold text-deep-aubergine">Recorded HR Decisions:</div>
                  {detail.hr_decisions.map((d) => (
                    <div key={d.id} className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs flex items-center justify-between">
                      <div>
                        <span className="font-bold uppercase">{d.decision}</span> by {d.reviewer_name}
                        {d.notes && <span className="text-deep-aubergine/80"> — &ldquo;{d.notes}&rdquo;</span>}
                      </div>
                      <span className="text-[10px] font-mono text-deep-aubergine/60">
                        {d.decided_at ? new Date(d.decided_at).toLocaleString() : ''}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Modify Editable Copy Drawer */}
              {modifyMode && (
                <div className="p-4 rounded-xl bg-marigold-light/60 border border-marigold space-y-3 text-xs">
                  <div className="font-bold text-deep-aubergine">Edit Recommendation Copy</div>
                  <div>
                    <label className="block font-semibold mb-1">Resolution Pathway</label>
                    <select
                      value={editedPath}
                      onChange={(e) => setEditedPath(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-ice-silver-dark bg-white"
                    >
                      <option value="Informal Conversation">Informal Conversation</option>
                      <option value="Neutral Mediation">Neutral Mediation</option>
                      <option value="Formal Investigation">Formal Investigation</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-semibold mb-1">Reviewer Rationale</label>
                    <textarea
                      rows={2}
                      value={editedRationale}
                      onChange={(e) => setEditedRationale(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-ice-silver-dark bg-white"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-1">Action Items (one per line)</label>
                    <textarea
                      rows={3}
                      value={editedActions}
                      onChange={(e) => setEditedActions(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-ice-silver-dark bg-white font-mono text-[11px]"
                    />
                  </div>
                  <div className="flex justify-end space-x-2">
                    <button
                      type="button"
                      onClick={() => setModifyMode(false)}
                      className="px-3 py-1.5 rounded-lg text-deep-aubergine/70 hover:text-deep-aubergine"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleDecision('modify')}
                      className="px-4 py-2 rounded-lg bg-deep-aubergine text-marigold font-bold hover:bg-aubergine-light"
                    >
                      Save Modified Decision
                    </button>
                  </div>
                </div>
              )}

              {/* Reviewer Notes + Approve / Modify / Reject / Resolve Controls */}
              {detail.status !== 'resolved' && detail.status !== 'closed' && (
                <div className="space-y-3 pt-1">
                  <textarea
                    rows={2}
                    value={decisionNotes}
                    onChange={(e) => setDecisionNotes(e.target.value)}
                    placeholder="Enter HR reviewer notes or rationale for your decision..."
                    className="w-full px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={actionLoading}
                        onClick={() => handleDecision('approve')}
                        className="px-4 py-2 rounded-xl bg-emerald-700 text-white hover:bg-emerald-800 text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                        <span>Approve</span>
                      </button>

                      <button
                        type="button"
                        disabled={actionLoading}
                        onClick={() => setModifyMode((v) => !v)}
                        className="px-4 py-2 rounded-xl bg-marigold text-deep-aubergine hover:bg-marigold-hover text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50"
                      >
                        <Edit3 className="w-4 h-4" />
                        <span>Modify</span>
                      </button>

                      <button
                        type="button"
                        disabled={actionLoading}
                        onClick={() => handleDecision('reject')}
                        className="px-4 py-2 rounded-xl bg-rose-700 text-white hover:bg-rose-800 text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50"
                      >
                        <XCircle className="w-4 h-4" />
                        <span>Reject</span>
                      </button>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={actionLoading}
                        onClick={handleDownstreamAction}
                        title="Please approve or modify this case before dispatching an action"
                        className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center space-x-1.5 transition-colors ${
                          hasApprovableDecision
                            ? 'bg-ice-silver-light border border-deep-aubergine text-deep-aubergine hover:bg-marigold-light'
                            : 'bg-ice-silver text-deep-aubergine/60 border border-ice-silver-dark hover:border-rose-400'
                        }`}
                      >
                        <Play className="w-3.5 h-3.5" />
                        <span>Dispatch Action</span>
                      </button>

                      <button
                        type="button"
                        disabled={actionLoading}
                        onClick={handleResolve}
                        title={
                          hasApprovableDecision
                            ? 'Transition ticket to resolved'
                            : 'Please approve or modify this case before resolving'
                        }
                        className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center space-x-1.5 transition-colors ${
                          hasApprovableDecision
                            ? 'bg-deep-aubergine text-marigold hover:bg-aubergine-light'
                            : 'bg-ice-silver text-deep-aubergine/60 border border-ice-silver-dark hover:border-rose-400'
                        }`}
                      >
                        <Check className="w-4 h-4" />
                        <span>Resolve Ticket</span>
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </section>

            {/* Immutable Audit Trail */}
            {detail.audit_events?.length > 0 && (
              <section className="bg-white rounded-xl p-5 border border-ice-silver-dark/50 shadow-sm space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine flex items-center">
                  <History className="w-4 h-4 text-marigold mr-2" />
                  Case Activity &amp; Audit History
                </h3>
                <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                  {detail.audit_events.map((ev) => (
                    <div key={ev.id} className="flex items-center justify-between text-[11px] bg-ice-silver-light/60 px-3 py-1.5 rounded-lg">
                      <div>
                        <span className="font-mono font-bold text-deep-aubergine">{ev.event_type}</span>{' '}
                        <span className="text-deep-aubergine/70">by {ev.actor_type}:{ev.actor_id}</span>
                      </div>
                      <span className="font-mono text-[10px] text-deep-aubergine/60">
                        {ev.created_at ? new Date(ev.created_at).toLocaleString() : ''}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
