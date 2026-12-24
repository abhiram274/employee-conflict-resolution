import React, { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from 'recharts';
import { fetchLeadershipDashboard, fetchBiasReport } from '../services/api';
import {
  BarChart3,
  ShieldAlert,
  Clock,
  RefreshCw,
  Download,
  Lock,
  FileSpreadsheet,
  AlertOctagon
} from 'lucide-react';

const CHART_COLORS = ['#3A0F34', '#EAAA00', '#6B2D63', '#059669', '#D97706', '#475569'];

export default function LeadershipAnalyticsView() {
  const [dashboard, setDashboard] = useState(null);
  const [biasReport, setBiasReport] = useState(null);
  const [selectedCaseIdx, setSelectedCaseIdx] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, bias] = await Promise.all([
        fetchLeadershipDashboard(),
        fetchBiasReport()
      ]);
      setDashboard(dash);
      setBiasReport(bias);
      setSelectedCaseIdx(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const downloadBlob = (content, filename, type) => {
    const blob = new Blob([content], { type });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  const handleExportRedactedAudit = () => {
    const cases = dashboard?.redacted_cases || [];
    const selected = cases[selectedCaseIdx];
    if (!selected) return;
    downloadBlob(
      JSON.stringify(selected, null, 2),
      `${selected.case_ref || 'redacted-case'}_audit_trail.json`,
      'application/json'
    );
  };

  const handleDownloadBiasMarkdown = () => {
    if (!biasReport?.markdown) return;
    downloadBlob(biasReport.markdown, 'bias_monitoring_report.md', 'text/markdown');
  };

  const summary = dashboard?.summary;
  const redactedCases = dashboard?.redacted_cases || [];
  const activeCase = redactedCases[selectedCaseIdx];

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 space-y-6">
      {/* Header Banner */}
      <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/50 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <BarChart3 className="w-5 h-5 text-marigold" />
            <h2 className="text-base font-bold text-deep-aubergine">
              Leadership Analytics &amp; Privacy-Redacted Dashboard
            </h2>
            <span className="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
              <Lock className="w-3 h-3 mr-1" />
              PII Redacted Path
            </span>
          </div>
          <p className="text-xs text-deep-aubergine/70 mt-1">
            All metrics, charts, and audit exports pass through strict server-side PII redaction. Inaccessible to employee accounts.
          </p>
        </div>

        <button
          onClick={loadAll}
          disabled={loading}
          className="px-3.5 py-2 rounded-xl bg-deep-aubergine text-marigold hover:bg-aubergine-light text-xs font-bold flex items-center space-x-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh Analytics</span>
        </button>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 font-medium flex items-center justify-between gap-2">
          <span>{error}</span>
          <button
            type="button"
            onClick={loadAll}
            className="px-3 py-1 rounded-lg bg-rose-700 text-white font-bold shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {loading && !summary && (
        <div className="bg-white rounded-2xl p-10 border border-ice-silver-dark/40 text-center text-xs text-deep-aubergine/70 animate-pulse">
          Loading redacted leadership analytics and bias-monitoring report...
        </div>
      )}

      {!loading && !error && summary && summary.total_tickets === 0 && (
        <div className="bg-white rounded-2xl p-10 border border-ice-silver-dark/40 text-center text-xs text-deep-aubergine/65">
          No ticket records exist yet to display analytics charts. Submit or seed grievance cases to populate the leadership dashboard.
        </div>
      )}

      {summary && summary.total_tickets > 0 && (
        <>
          {/* KPI Summary Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white rounded-xl p-4 border border-ice-silver-dark/40 shadow-sm">
              <div className="text-xs text-deep-aubergine/70 font-semibold">Total Cases</div>
              <div className="text-2xl font-bold text-deep-aubergine mt-1">{summary.total_tickets}</div>
            </div>
            <div className="bg-white rounded-xl p-4 border border-ice-silver-dark/40 shadow-sm">
              <div className="text-xs text-deep-aubergine/70 font-semibold flex items-center">
                <Clock className="w-3.5 h-3.5 text-marigold mr-1" />
                Pending HR Review
              </div>
              <div className="text-2xl font-bold text-deep-aubergine mt-1">{summary.pending_review_count}</div>
            </div>
            <div className="bg-white rounded-xl p-4 border border-ice-silver-dark/40 shadow-sm">
              <div className="text-xs text-rose-700 font-semibold flex items-center">
                <ShieldAlert className="w-3.5 h-3.5 mr-1" />
                Overdue SLA Breaches
              </div>
              <div className="text-2xl font-bold text-rose-700 mt-1">{summary.overdue_sla_count}</div>
            </div>
            <div className="bg-white rounded-xl p-4 border border-ice-silver-dark/40 shadow-sm">
              <div className="text-xs text-amber-800 font-semibold flex items-center">
                <AlertOctagon className="w-3.5 h-3.5 mr-1" />
                Escalated Cases
              </div>
              <div className="text-2xl font-bold text-amber-800 mt-1">{summary.escalated_count}</div>
            </div>
          </div>

          {/* 4 Required Recharts Visualizations */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* 1. Conflict Hotspots: Ticket Count by Department (Bar) */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/40 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-4">
                1. Conflict Hotspots — Ticket Count by Department
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.conflict_hotspots || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DDE3E8" />
                    <XAxis dataKey="department" tick={{ fontSize: 11, fill: '#3A0F34' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#3A0F34' }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Tickets" fill="#3A0F34" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 2. Average Resolution Time by Severity (Bar) */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/40 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-4">
                2. Average Resolution Time by Severity (Hours)
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.avg_resolution_time_by_severity || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DDE3E8" />
                    <XAxis dataKey="severity" tick={{ fontSize: 11, fill: '#3A0F34' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#3A0F34' }} />
                    <Tooltip />
                    <Bar dataKey="avg_hours" name="Avg Hours" fill="#EAAA00" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 3. Escalation Rate Over Time (Line) */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/40 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-4">
                3. Escalation Rate Over Time (%)
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dashboard.escalation_rate_over_time || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DDE3E8" />
                    <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#3A0F34' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#3A0F34' }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line
                      type="monotone"
                      dataKey="escalation_rate_pct"
                      name="Escalation Rate (%)"
                      stroke="#3A0F34"
                      strokeWidth={2.5}
                      dot={{ fill: '#EAAA00', r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 4. Category Distribution (Pie) */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/40 shadow-sm">
              <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine mb-4">
                4. Category Distribution
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={dashboard.category_distribution || []}
                      dataKey="count"
                      nameKey="category"
                      cx="50%"
                      cy="50%"
                      outerRadius={82}
                      label={({ name, percent }) => `${String(name).slice(0, 16)} (${Math.round(percent * 100)}%)`}
                    >
                      {(dashboard.category_distribution || []).map((_, idx) => (
                        <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Redacted Audit Trail Export + Bias-Monitoring Report */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Redacted Case Audit Trail Export */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/50 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine">
                  Redacted Case Audit Trail Export
                </h3>
                <button
                  type="button"
                  disabled={!activeCase}
                  onClick={handleExportRedactedAudit}
                  className="px-3 py-1.5 rounded-lg bg-marigold text-deep-aubergine hover:bg-marigold-hover text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export Redacted Audit</span>
                </button>
              </div>

              {redactedCases.length > 0 ? (
                <>
                  <select
                    value={selectedCaseIdx}
                    onChange={(e) => setSelectedCaseIdx(Number(e.target.value))}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/50 font-medium"
                  >
                    {redactedCases.map((c, idx) => (
                      <option key={idx} value={idx}>
                        {c.case_ref} · {c.department} · {c.category} ({c.severity}, {c.status})
                      </option>
                    ))}
                  </select>

                  {activeCase && (
                    <div className="bg-ice-silver-light/60 rounded-xl p-3.5 text-xs space-y-2 border border-ice-silver-dark/30">
                      <div className="flex flex-wrap justify-between gap-2">
                        <span><strong>Policy Version:</strong> {activeCase.policy_version_label}</span>
                        <span><strong>Audit Events:</strong> {activeCase.audit_events?.length || 0}</span>
                      </div>
                      <p className="text-deep-aubergine/85 italic">{activeCase.summary}</p>
                    </div>
                  )}
                </>
              ) : (
                <div className="text-xs text-deep-aubergine/60">No redacted case records available.</div>
              )}
            </div>

            {/* Bias-Monitoring Pass Summary */}
            <div className="bg-white rounded-2xl p-5 border border-ice-silver-dark/50 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-deep-aubergine flex items-center">
                  <FileSpreadsheet className="w-4 h-4 text-marigold mr-1.5" />
                  Bias-Monitoring Pass (Anonymised Closed Cases)
                </h3>
                <button
                  type="button"
                  disabled={!biasReport?.markdown}
                  onClick={handleDownloadBiasMarkdown}
                  className="px-3 py-1.5 rounded-lg bg-deep-aubergine text-marigold hover:bg-aubergine-light text-xs font-bold flex items-center space-x-1.5 disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download Markdown Report</span>
                </button>
              </div>

              {biasReport && (
                <div className="space-y-2 text-xs">
                  <div className="p-2.5 rounded-lg bg-marigold-light/70 border border-marigold text-[11px] text-deep-aubergine">
                    <strong>Monitoring Caveat:</strong> Demonstrates monitoring on {biasReport.sampled_closed_tickets} anonymised closed tickets — does <strong>not</strong> certify fairness.
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <div className="bg-ice-silver-light/60 p-2.5 rounded-lg">
                      <div className="font-bold text-[11px] mb-1">Mean Severity by Department</div>
                      {(biasReport.by_department || []).map((row) => (
                        <div key={row.group} className="flex justify-between text-[11px]">
                          <span>{row.group} ({row.count})</span>
                          <span className="font-mono font-bold">{row.mean_severity.toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                    <div className="bg-ice-silver-light/60 p-2.5 rounded-lg">
                      <div className="font-bold text-[11px] mb-1">Mean Severity by Tenure Band</div>
                      {(biasReport.by_tenure_band || []).map((row) => (
                        <div key={row.group} className="flex justify-between text-[11px]">
                          <span>{row.group} ({row.count})</span>
                          <span className="font-mono font-bold">{row.mean_severity.toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
