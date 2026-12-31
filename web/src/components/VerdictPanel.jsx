import React, { useEffect, useState } from 'react';
import { requestHumanReview, submitConversationTicket } from '../services/api';
import { getClassificationMeta, classifyScoreFallback } from '../utils/classification';
import { ShieldCheck, ShieldAlert, HelpCircle, CheckCircle, Clock, BookOpen, AlertTriangle, Layers, GitBranch, Send } from 'lucide-react';

export default function VerdictPanel({ verdictData, employeeId, conversationId, onTicketSubmitted }) {
  const [requestedReview, setRequestedReview] = useState(false);
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewEventId, setReviewEventId] = useState(null);
  const [reviewError, setReviewError] = useState(null);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [promptDismissed, setPromptDismissed] = useState(false);

  // Reset review request state whenever a new verdict/conversation is loaded
  useEffect(() => {
    setRequestedReview(false);
    setReviewLoading(false);
    setReviewEventId(null);
    setReviewError(null);
    setSubmitLoading(false);
    setSubmitError(null);
    setPromptDismissed(false);
  }, [conversationId, verdictData?.verdict, verdictData?.ticket_id]);

  if (!verdictData || verdictData.is_clarifying) {
    return null;
  }

  const {
    verdict,
    cited_clause_refs,
    retrieved_chunks,
    ticket_id,
    category,
    severity,
    severity_rationale,
    aggravating_factors,
    suggested_path,
    path_label,
    path_rationale,
    confidence_classification,
    top_similarity_score,
    scoring
  } = verdictData;

  const handleRequestReview = async () => {
    setReviewLoading(true);
    setReviewError(null);
    try {
      const res = await requestHumanReview(
        employeeId,
        conversationId,
        `Employee requested human review for automated verdict '${verdict}'.`
      );
      setRequestedReview(true);
      setReviewEventId(res.event_id);
    } catch (err) {
      setReviewError(err.message || 'Failed to submit review request.');
    } finally {
      setReviewLoading(false);
    }
  };

  const handleConfirmSubmitTicket = async () => {
    if (!conversationId || submitLoading) return;
    setSubmitLoading(true);
    setSubmitError(null);
    try {
      const res = await submitConversationTicket(conversationId);
      if (onTicketSubmitted) {
        onTicketSubmitted(res);
      }
    } catch (err) {
      setSubmitError(err.message || 'Failed to submit HR ticket.');
    } finally {
      setSubmitLoading(false);
    }
  };

  const citedChunks = (retrieved_chunks || []).filter((c) =>
    (cited_clause_refs || []).includes(c.clause_ref)
  );

  const overallCls =
    confidence_classification ||
    classifyScoreFallback(top_similarity_score, scoring?.classification_ranges);
  const overallClsMeta = getClassificationMeta(overallCls);

  return (
    <div className="mt-6 border-2 border-deep-aubergine bg-ice-silver-light rounded-xl p-5 shadow-lg transition-all animate-fadeIn space-y-4">
      {/* Header bar of Verdict Panel */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ice-silver-dark/40 pb-4">
        <div className="flex items-center space-x-3">
          {verdict === 'eligible' && (
            <div className="p-2 rounded-lg bg-emerald-100 text-emerald-800">
              <ShieldCheck className="w-6 h-6" />
            </div>
          )}
          {verdict === 'ineligible' && (
            <div className="p-2 rounded-lg bg-marigold-light text-deep-aubergine">
              <ShieldAlert className="w-6 h-6" />
            </div>
          )}
          {verdict === 'needs_info' && (
            <div className="p-2 rounded-lg bg-blue-100 text-blue-800">
              <HelpCircle className="w-6 h-6" />
            </div>
          )}

          <div>
            <h3 className="text-base font-bold text-deep-aubergine tracking-tight">
              Official Eligibility Determination
            </h3>
            <p className="text-xs text-deep-aubergine/70">
              Policy-grounded assessment based on active handbook standards
            </p>
          </div>
        </div>

        {/* Status & Classification Badges */}
        <div className="flex flex-wrap items-center gap-2">
          {top_similarity_score != null && (
            <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold border ${overallClsMeta.className}`}>
              {overallClsMeta.label} Confidence ({(Number(top_similarity_score) * 100).toFixed(0)}%)
            </span>
          )}

          {severity && verdict === 'eligible' && (
            <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold uppercase ${
              severity === 'severe'
                ? 'bg-rose-700 text-white'
                : severity === 'moderate'
                ? 'bg-amber-600 text-white'
                : 'bg-emerald-600 text-white'
            }`}>
              Severity: {severity}
            </span>
          )}

          {verdict === 'eligible' && (
            <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-emerald-700 text-white shadow-sm">
              <CheckCircle className="w-3.5 h-3.5 mr-1" />
              Eligible for Formal Grievance
            </span>
          )}
          {verdict === 'ineligible' && (
            <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-marigold text-deep-aubergine shadow-sm border border-marigold-hover">
              <AlertTriangle className="w-3.5 h-3.5 mr-1" />
              Not Eligible for Formal Escalation
            </span>
          )}
          {verdict === 'needs_info' && (
            <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-amber-500 text-white shadow-sm">
              <Clock className="w-3.5 h-3.5 mr-1" />
              Requires Clarification
            </span>
          )}
        </div>
      </div>

      {/* Ticket Details (if Eligible & Confirmed) */}
      {verdict === 'eligible' && ticket_id && (
        <div className="bg-white/90 border border-emerald-200 rounded-lg p-3.5 text-xs text-deep-aubergine flex flex-wrap items-center justify-between gap-2 shadow-sm">
          <div>
            <span className="font-semibold text-emerald-900">Registered Intake Ticket: </span>
            <code className="bg-emerald-50 text-emerald-800 font-mono font-bold px-2 py-0.5 rounded border border-emerald-300">
              {ticket_id}
            </code>
          </div>
          <div className="text-deep-aubergine/80 flex items-center">
            <Clock className="w-3.5 h-3.5 mr-1 text-emerald-700" />
            <span>
              SLA Deadline:{' '}
              <strong>
                {verdictData.sla_deadline
                  ? `${new Date(verdictData.sla_deadline).toLocaleString()} (${verdictData.sla_hours || ''}h)`
                  : 'Assigned in Queue'}
              </strong>
            </span>
          </div>
        </div>
      )}

      {/* Explicit Confirmation Gate before raising ticket to HR */}
      {verdict === 'eligible' && !ticket_id && (verdictData.can_submit_ticket !== false) && (
        <div className="bg-amber-50/90 border-2 border-marigold rounded-xl p-4 text-xs text-deep-aubergine shadow-sm space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <p className="text-sm font-bold text-deep-aubergine">
                Raise Formal Ticket to HR?
              </p>
              <p className="text-deep-aubergine/80">
                This issue is eligible for formal HR review. No ticket has been submitted yet — please confirm if you want to raise this ticket to HR.
              </p>
            </div>
            {!promptDismissed ? (
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleConfirmSubmitTicket}
                  disabled={submitLoading || !conversationId}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-deep-aubergine text-white font-bold hover:bg-deep-aubergine/90 disabled:opacity-50 transition-colors shadow-sm"
                >
                  <Send className="w-3.5 h-3.5 text-marigold" />
                  <span>{submitLoading ? 'Submitting...' : 'Yes, Raise Ticket to HR'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setPromptDismissed(true)}
                  disabled={submitLoading}
                  className="px-3 py-2 rounded-lg bg-white border border-deep-aubergine/20 text-deep-aubergine font-semibold hover:bg-ice-silver-light transition-colors"
                >
                  No, Not Now
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setPromptDismissed(false)}
                className="px-3 py-1.5 rounded-lg bg-white border border-deep-aubergine/20 text-deep-aubergine font-semibold hover:bg-ice-silver-light transition-colors"
              >
                Re-open Ticket Submission
              </button>
            )}
          </div>
          {promptDismissed && (
            <p className="text-[11px] text-deep-aubergine/75 italic">
              No ticket was submitted to HR. You can still raise it anytime using the button above.
            </p>
          )}
          {submitError && (
            <p className="text-[11px] text-rose-700 font-semibold">{submitError}</p>
          )}
        </div>
      )}

      {/* Compliance & Severity Assessment Card (no internal agent names) */}
      {verdict === 'eligible' && category && (
        <div className="bg-white rounded-lg border border-ice-silver-dark/40 p-3.5 text-xs shadow-sm space-y-2">
          <div className="flex items-center justify-between font-bold text-deep-aubergine">
            <span className="flex items-center">
              <Layers className="w-4 h-4 mr-1.5 text-marigold" />
              Compliance Classification &amp; Severity Assessment
            </span>
            <span className="text-[11px] font-semibold text-deep-aubergine/70">Category: {category}</span>
          </div>
          <p className="text-deep-aubergine/90">
            <strong>Severity Rationale:</strong> {severity_rationale || 'Evaluated against company handbook conduct rubric.'}
          </p>
          {aggravating_factors && aggravating_factors.length > 0 && (
            <div className="text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded p-2">
              <strong>Key Risk Factors:</strong> {aggravating_factors.join(', ')}
            </div>
          )}
        </div>
      )}

      {/* Suggested Resolution Pathway (no internal agent names or other employees' cases) */}
      {verdict === 'eligible' && suggested_path && (
        <div className="bg-white rounded-lg border border-ice-silver-dark/40 p-3.5 text-xs shadow-sm space-y-2">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
            <div className="flex items-center">
              <GitBranch className="w-4 h-4 mr-1.5 text-marigold" />
              <span className="font-bold text-deep-aubergine mr-1.5">Suggested Resolution Pathway:</span>
              <span className="font-semibold text-emerald-800 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                {suggested_path}
              </span>
            </div>
            <span className="text-[10px] text-amber-900 font-bold bg-amber-100 px-2 py-0.5 rounded">
              {path_label || 'RECOMMENDATION ONLY - REQUIRES HR APPROVAL'}
            </span>
          </div>
          {path_rationale && (
            <p className="text-deep-aubergine/80 text-[11px]">{path_rationale}</p>
          )}
        </div>
      )}

      {/* Quoted Governing Policy Clauses */}
      <div>
        <h4 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine/80 mb-2 flex items-center">
          <BookOpen className="w-3.5 h-3.5 mr-1.5 text-marigold" />
          Governing Policy Clause(s)
        </h4>

        {citedChunks.length > 0 ? (
          <div className="space-y-2">
            {citedChunks.map((chunk) => {
              const cCls =
                chunk.classification ||
                classifyScoreFallback(chunk.similarity_score, scoring?.classification_ranges);
              const cMeta = getClassificationMeta(cCls);
              return (
                <div
                  key={chunk.id}
                  className="bg-white border-l-4 border-deep-aubergine rounded-r-lg p-3 text-xs shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-deep-aubergine mb-1">
                    <span>Clause {chunk.clause_ref}: {chunk.title}</span>
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${cMeta.className}`}>
                      {cMeta.label} Match ({(Number(chunk.similarity_score) * 100).toFixed(0)}%)
                    </span>
                  </div>
                  <p className="text-deep-aubergine/90 italic leading-relaxed">
                    &ldquo;{chunk.content}&rdquo;
                  </p>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="bg-white/80 border border-ice-silver-dark/40 rounded-lg p-3 text-xs text-deep-aubergine/80">
            {cited_clause_refs && cited_clause_refs.length > 0 ? (
              <span>Governing clause reference: <strong>{cited_clause_refs.join(', ')}</strong></span>
            ) : (
              <span>No governing clause met the required similarity threshold.</span>
            )}
          </div>
        )}
      </div>

      {/* Human Review Button for Ineligible Verdicts */}
      {verdict === 'ineligible' && (
        <div className="pt-3 border-t border-ice-silver-dark/40 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div className="text-xs text-deep-aubergine/80">
            Disagree with this automated determination? You have the right to request an independent human review.
          </div>

          {!requestedReview ? (
            <button
              onClick={handleRequestReview}
              disabled={reviewLoading}
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg text-xs font-bold bg-marigold text-deep-aubergine hover:bg-marigold-hover transition-colors shadow-sm focus:outline-none focus:ring-2 focus:ring-marigold"
            >
              {reviewLoading ? 'Submitting Request...' : 'Request human review of this decision'}
            </button>
          ) : (
            <div className="inline-flex items-center px-3 py-1.5 rounded-lg bg-emerald-100 border border-emerald-300 text-emerald-800 text-xs font-semibold">
              <CheckCircle className="w-3.5 h-3.5 mr-1.5 text-emerald-700" />
              <span>Human Review Requested (Audit Log: {reviewEventId ? reviewEventId.slice(0, 8) : 'Logged'})</span>
            </div>
          )}
        </div>
      )}

      {reviewError && (
        <p className="mt-2 text-xs text-rose-600 font-medium">{reviewError}</p>
      )}
    </div>
  );
}
