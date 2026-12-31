import React, { useEffect, useState } from 'react';
import { fetchTickets, fetchMyConversations } from '../services/api';
import {
  MessageSquarePlus,
  FileText,
  Clock,
  CheckCircle2,
  BookOpen,
  ArrowRight,
  MessageSquareText,
  Sparkles,
  RefreshCw,
  ShieldCheck
} from 'lucide-react';

export default function EmployeeDashboardView({ currentUser, onOpenChat, onOpenTickets, onOpenPolicies }) {
  const [tickets, setTickets] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [tRes, cRes] = await Promise.all([
        fetchTickets('all'),
        fetchMyConversations()
      ]);
      setTickets(tRes.tickets || []);
      setConversations(cRes.conversations || []);
    } catch (err) {
      setError(err.message || 'Unable to load your dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [currentUser.id]);

  const totalCount = tickets.length;
  const activeCount = tickets.filter((t) => ['intake_complete', 'in_review', 'approved_pending_resolution'].includes(t.status)).length;
  const resolvedCount = tickets.filter((t) => ['resolved', 'closed'].includes(t.status)).length;
  const pendingReviewCount = tickets.filter((t) => t.status === 'in_review').length;

  const firstName = currentUser?.name?.split(' ')[0] || 'there';

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 space-y-6 animate-fadeIn">
      {/* Warm Welcome Hero */}
      <div className="warm-hero-surface rounded-3xl p-6 sm:p-8 border border-cream-dark/80 shadow-soft flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="space-y-2.5 max-w-2xl">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-cream-light/90 border border-cream-dark text-[11px] font-semibold text-soft-plum">
            <Sparkles className="w-3.5 h-3.5 text-peach-accent" />
            Confidential Employee Portal · {currentUser?.department}
          </span>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-espresso">
            Hello, {firstName}. How can we support you today?
          </h1>
          <p className="text-sm text-espresso-soft">
            Everything you share stays private to your account. Start a new AI-guided conversation, resume saved chats, or track active HR reviews.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => onOpenChat(null)}
            className="px-5 py-3 rounded-2xl bg-espresso text-cream-light hover:bg-soft-plum text-xs font-bold shadow-soft transition-all flex items-center gap-2"
          >
            <MessageSquarePlus className="w-4 h-4 text-soft-peach" />
            <span>Start a New Complaint</span>
          </button>
          <button
            type="button"
            onClick={onOpenPolicies}
            className="px-4 py-3 rounded-2xl bg-cream-light hover:bg-lavender-light border border-cream-dark text-espresso text-xs font-bold transition-all flex items-center gap-2"
          >
            <BookOpen className="w-4 h-4 text-soft-plum" />
            <span>Browse Policies</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between">
          <span>{error}</span>
          <button onClick={loadData} className="px-3 py-1 rounded-xl bg-espresso text-cream-light font-bold">
            Retry
          </button>
        </div>
      )}

      {/* 4 Personal KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl p-5 bg-peach-light/85 border border-soft-peach shadow-soft-card">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-espresso-soft">Total Submitted</span>
            <FileText className="w-4 h-4 text-peach-accent" />
          </div>
          <div className="text-3xl font-extrabold text-espresso">{loading ? '—' : totalCount}</div>
          <div className="text-[11px] text-espresso-soft mt-1">Your conflict tickets</div>
        </div>

        <div className="rounded-2xl p-5 bg-lavender-light/85 border border-pastel-lavender shadow-soft-card">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-espresso-soft">Active Cases</span>
            <Clock className="w-4 h-4 text-soft-plum" />
          </div>
          <div className="text-3xl font-extrabold text-espresso">{loading ? '—' : activeCount}</div>
          <div className="text-[11px] text-espresso-soft mt-1">{pendingReviewCount} pending HR review</div>
        </div>

        <div className="rounded-2xl p-5 bg-sage-light/85 border border-muted-sage shadow-soft-card">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-espresso-soft">Resolved</span>
            <CheckCircle2 className="w-4 h-4 text-sage-deep" />
          </div>
          <div className="text-3xl font-extrabold text-espresso">{loading ? '—' : resolvedCount}</div>
          <div className="text-[11px] text-espresso-soft mt-1">Human-approved outcomes</div>
        </div>

        <div className="rounded-2xl p-5 bg-cream-light border border-cream-dark shadow-soft-card">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-espresso-soft">Saved Chats</span>
            <MessageSquareText className="w-4 h-4 text-soft-plum" />
          </div>
          <div className="text-3xl font-extrabold text-espresso">{loading ? '—' : conversations.length}</div>
          <div className="text-[11px] text-espresso-soft mt-1">Private DB history</div>
        </div>
      </div>

      {/* Main Content Split: Saved Chats + Recent Tickets */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Saved Chat History */}
        <section className="soft-card rounded-3xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-extrabold text-espresso">Your Saved AI Conversations</h2>
              <p className="text-[11px] text-espresso-soft">Persisted privately in PostgreSQL across sessions</p>
            </div>
            <button
              onClick={loadData}
              className="p-2 rounded-full bg-warm-cream hover:bg-peach-light border border-cream-dark text-soft-plum"
              title="Refresh"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>

          {!loading && conversations.length === 0 ? (
            <div className="rounded-2xl p-8 bg-warm-cream/60 border border-cream-dark/60 text-center space-y-2">
              <MessageSquareText className="w-7 h-7 text-lavender-accent mx-auto" />
              <div className="text-xs font-bold text-espresso">No saved conversations yet</div>
              <p className="text-[11px] text-espresso-soft">Start a conversation with the AI Assistant and it will stay saved here.</p>
            </div>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {conversations.slice(0, 6).map((c) => (
                <button
                  key={c.id}
                  onClick={() => onOpenChat(c.id)}
                  className="w-full text-left p-3.5 rounded-2xl bg-warm-cream/70 hover:bg-lavender-light/70 border border-cream-dark hover:border-lavender-accent/60 transition-all flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-espresso truncate">{c.title}</span>
                      {c.ticket_id && (
                        <span className="text-[9px] font-mono font-bold px-2 py-0.5 rounded-full bg-sage-light text-sage-deep border border-muted-sage shrink-0">
                          {c.ticket_id}
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-espresso-soft truncate mt-0.5">
                      {c.preview || `${c.message_count} message(s)`}
                    </div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-espresso-soft shrink-0" />
                </button>
              ))}
            </div>
          )}
        </section>

        {/* Recent Tickets */}
        <section className="soft-card rounded-3xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-extrabold text-espresso">Recent Conflict Tickets</h2>
              <p className="text-[11px] text-espresso-soft">Real-time status of your submitted cases</p>
            </div>
            <button
              onClick={onOpenTickets}
              className="text-xs font-bold text-soft-plum hover:text-espresso inline-flex items-center gap-1"
            >
              <span>View all</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {!loading && tickets.length === 0 ? (
            <div className="rounded-2xl p-8 bg-warm-cream/60 border border-cream-dark/60 text-center space-y-2">
              <ShieldCheck className="w-7 h-7 text-sage-deep mx-auto" />
              <div className="text-xs font-bold text-espresso">No tickets submitted yet</div>
              <p className="text-[11px] text-espresso-soft">Eligible concerns raised in AI Assistant automatically create a tracked ticket.</p>
            </div>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {tickets.slice(0, 5).map((t) => (
                <button
                  key={t.id}
                  onClick={onOpenTickets}
                  className="w-full text-left p-3.5 rounded-2xl bg-warm-cream/70 hover:bg-peach-light/60 border border-cream-dark transition-all flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[11px] font-bold text-soft-plum">{t.id}</span>
                      <span className="text-xs font-bold text-espresso truncate">{t.category}</span>
                    </div>
                    <div className="text-[11px] text-espresso-soft truncate mt-0.5">{t.summary}</div>
                  </div>
                  <span className="text-[10px] font-bold uppercase px-2.5 py-1 rounded-full bg-cream-light border border-cream-dark text-espresso shrink-0">
                    {t.status.replace(/_/g, ' ')}
                  </span>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* 4-Step Resolution Journey (Inspired by Reference Image) */}
      <section className="soft-card rounded-3xl p-6">
        <div className="flex items-center justify-between mb-5">
          <div>
            <span className="inline-block px-2.5 py-0.5 rounded-full bg-peach-light text-[10px] font-bold text-espresso mb-1">
              How It Works
            </span>
            <h3 className="text-base font-extrabold text-espresso">A Simple 4-Step Resolution Process</h3>
          </div>
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { num: '1', title: 'Submit Your Concern', desc: 'Share the issue privately in the AI Assistant.', bg: 'bg-peach-light/70 border-soft-peach' },
            { num: '2', title: 'AI Analysis', desc: 'Policy clauses, facts & severity are grounded automatically.', bg: 'bg-lavender-light/70 border-pastel-lavender' },
            { num: '3', title: 'HR Human Review', desc: 'A reviewer approves, modifies, or rejects every case.', bg: 'bg-cream-light border-cream-dark' },
            { num: '4', title: 'Resolution', desc: 'Track your outcome and full immutable timeline.', bg: 'bg-sage-light/70 border-muted-sage' },
          ].map((step) => (
            <div key={step.num} className={`rounded-2xl p-4 border ${step.bg} space-y-2`}>
              <div className="w-7 h-7 rounded-full bg-pastel-lavender border border-lavender-accent/40 text-soft-plum font-extrabold text-xs flex items-center justify-center">
                {step.num}
              </div>
              <div className="text-xs font-bold text-espresso">{step.title}</div>
              <div className="text-[11px] text-espresso-soft leading-relaxed">{step.desc}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
