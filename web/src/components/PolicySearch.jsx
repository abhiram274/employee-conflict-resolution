import React, { useState, useEffect } from 'react';
import {
  searchPolicy,
  fetchPolicyVersions,
  uploadPolicyDocument,
  activatePolicyVersion,
  deletePolicyVersion
} from '../services/api';
import { getClassificationMeta, classifyScoreFallback } from '../utils/classification';
import { Search, BookOpen, Upload, Layers, CheckCircle, FileText, AlertCircle, Trash2 } from 'lucide-react';

export default function PolicySearch({ currentUser }) {
  const [query, setQuery] = useState('');
  const [k, setK] = useState(5);
  const [results, setResults] = useState([]);
  const [scoringConfig, setScoringConfig] = useState(null);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [versions, setVersions] = useState([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [versionsError, setVersionsError] = useState(null);
  
  // Upload modal state
  const [showUpload, setShowUpload] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadLabel, setUploadLabel] = useState('v1.1-Handbook');
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [uploadSummary, setUploadSummary] = useState(null);

  const handleSearch = async (searchQuery = query) => {
    if (!searchQuery.trim()) {
      setResults([]);
      setSearchError(null);
      return;
    }
    setLoading(true);
    setSearchError(null);
    try {
      const data = await searchPolicy(searchQuery, k);
      setResults(data.results || []);
      if (data.scoring) setScoringConfig(data.scoring);
    } catch (err) {
      setSearchError(err.message || 'Unable to search policy handbook.');
    } finally {
      setLoading(false);
    }
  };

  const loadVersions = async () => {
    setLoadingVersions(true);
    setVersionsError(null);
    try {
      const v = await fetchPolicyVersions();
      setVersions(v);
    } catch (err) {
      setVersionsError(err.message || 'Unable to load policy versions.');
    } finally {
      setLoadingVersions(false);
    }
  };

  useEffect(() => {
    handleSearch();
    loadVersions();
  }, []);

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!uploadFile) return;
    setUploadLoading(true);
    setUploadSummary(null);
    setUploadError(null);
    try {
      const res = await uploadPolicyDocument(uploadFile, uploadLabel);
      setUploadSummary(res.summary);
      loadVersions();
      handleSearch();
    } catch (err) {
      setUploadError(err.message || 'Policy upload failed.');
    } finally {
      setUploadLoading(false);
    }
  };

  const handleActivateVersion = async (versionId) => {
    setVersionsError(null);
    try {
      await activatePolicyVersion(versionId);
      await loadVersions();
      await handleSearch();
    } catch (err) {
      setVersionsError(err.message || 'Unable to activate policy version.');
    }
  };

  const handleDeleteVersion = async (versionId) => {
    setVersionsError(null);
    try {
      await deletePolicyVersion(versionId);
      await loadVersions();
      await handleSearch();
    } catch (err) {
      setVersionsError(err.message || 'Unable to remove policy version.');
    }
  };

  const sampleQueries = [
    "Retaliation against whistleblower reporting fraud",
    "Denial of parental leave after childbirth",
    "Unpaid overtime beyond 40 hours per week",
    "Arbitrary cancellation of approved vacation",
    "Bullying, public humiliation and manufactured deadlines",
    "Secondary employment and moonlighting rules"
  ];

  return (
    <div className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
      
      {/* Top Banner */}
      <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2 text-deep-aubergine font-bold text-lg">
            <BookOpen className="w-5 h-5 text-marigold" />
            <h2>Policy Knowledge Base &amp; Search</h2>
          </div>
          <p className="text-xs text-deep-aubergine/70 mt-1 max-w-2xl">
            Search active company handbook clauses by plain-language situation. Only relevant matches meeting the minimum relevance threshold are displayed.
          </p>
        </div>

        {currentUser?.auth_role === 'hr_reviewer' && (
          <button
            onClick={() => setShowUpload(!showUpload)}
            className="flex items-center space-x-2 px-4 py-2 rounded-xl bg-deep-aubergine text-white hover:bg-aubergine-light text-xs font-semibold shadow transition-colors"
          >
            <Upload className="w-4 h-4 text-marigold" />
            <span>Upload Policy Handbook</span>
          </button>
        )}
      </div>

      {/* Upload Drawer / Form */}
      {showUpload && (
        <div className="bg-ice-silver-light border-2 border-deep-aubergine rounded-2xl p-5 shadow-md">
          <h3 className="font-bold text-deep-aubergine text-sm mb-3 flex items-center">
            <FileText className="w-4 h-4 mr-1.5 text-marigold" />
            Ingest Policy Document (.pdf, .docx, .txt)
          </h3>
          <form onSubmit={handleUploadSubmit} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-deep-aubergine mb-1">Version Label</label>
                <input
                  type="text"
                  value={uploadLabel}
                  onChange={(e) => setUploadLabel(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-lg border border-ice-silver-dark bg-white focus:outline-none focus:ring-2 focus:ring-marigold"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-deep-aubergine mb-1">Select File (.docx, .pdf, .txt)</label>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md"
                  onChange={(e) => setUploadFile(e.target.files[0])}
                  className="w-full text-xs text-deep-aubergine file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-deep-aubergine file:text-white hover:file:bg-aubergine-light cursor-pointer"
                  required
                />
              </div>
            </div>

            <div className="flex items-center justify-end space-x-3">
              <button
                type="button"
                onClick={() => setShowUpload(false)}
                className="px-3 py-1.5 text-xs font-medium text-deep-aubergine/70 hover:text-deep-aubergine"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={uploadLoading}
                className="px-4 py-2 text-xs font-bold rounded-lg bg-marigold text-deep-aubergine hover:bg-marigold-hover disabled:opacity-50 shadow-sm"
              >
                {uploadLoading ? 'Processing Handbook...' : 'Upload & Index Handbook'}
              </button>
            </div>
          </form>

          {uploadError && (
            <div className="mt-4 p-3 rounded-lg bg-rose-50 border border-rose-300 text-xs text-rose-900 flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-700" />
              <span>{uploadError}</span>
            </div>
          )}

          {uploadSummary && (
            <div className="mt-4 p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-900">
              <div className="font-bold flex items-center mb-1">
                <CheckCircle className="w-4 h-4 mr-1 text-emerald-600" />
                Ingestion Completed Successfully!
              </div>
              <div>Version: <strong>{uploadSummary.label}</strong> ({uploadSummary.filename})</div>
              <div>Chunks Created: <strong>{uploadSummary.chunks_created}</strong> | Average Tokens: <strong>{uploadSummary.average_token_length}</strong></div>
            </div>
          )}
        </div>
      )}

      {/* Active Policy Version & History */}
      <div className="bg-white rounded-2xl p-4 border border-ice-silver-dark/40 shadow-sm flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Layers className="w-4 h-4 text-marigold" />
          <span className="font-bold text-deep-aubergine">Ingested Policy Versions:</span>
          {loadingVersions && <span className="text-deep-aubergine/60">Loading versions...</span>}
          {!loadingVersions && versionsError && (
            <span className="text-rose-700">{versionsError}</span>
          )}
          {!loadingVersions && !versionsError && versions.length === 0 && (
            <span className="text-deep-aubergine/60">No policy versions ingested yet.</span>
          )}
          {versions.map((v) => (
            <div
              key={v.id}
              className={`inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full font-mono text-[11px] border ${
                v.is_active
                  ? 'bg-deep-aubergine text-marigold border-deep-aubergine font-bold'
                  : 'bg-ice-silver-light text-deep-aubergine/70 border-ice-silver-dark/40'
              }`}
            >
              <span>{v.label} ({v.source_filename}){v.is_active ? ' · ACTIVE' : ''}</span>
              {currentUser?.auth_role === 'hr_reviewer' && !v.is_active && (
                <button
                  type="button"
                  onClick={() => handleActivateVersion(v.id)}
                  className="ml-1 px-1.5 py-0.5 rounded bg-marigold text-deep-aubergine font-sans font-bold text-[10px] hover:bg-marigold-hover"
                >
                  Activate
                </button>
              )}
              {currentUser?.auth_role === 'hr_reviewer' && (
                <button
                  type="button"
                  onClick={() => handleDeleteVersion(v.id)}
                  title="Delete policy version"
                  className="ml-1 inline-flex items-center space-x-1 px-1.5 py-0.5 rounded text-rose-700 hover:bg-rose-600 hover:text-white transition-colors font-sans font-semibold text-[10px]"
                >
                  <Trash2 className="w-3 h-3" />
                  <span>Delete</span>
                </button>
              )}
            </div>
          ))}
        </div>
        <span className="text-[11px] text-deep-aubergine/60">
          Isolated to {currentUser?.company_name || 'your company'} · Searches target the active version
        </span>
      </div>

      {/* Search Input Bar */}
      <div className="bg-white rounded-2xl p-4 border border-ice-silver-dark/40 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <Search className="w-4 h-4 absolute left-3 top-3 text-deep-aubergine/50" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
              placeholder="Search policies (e.g. 'maternity leave protection', 'retaliation for reporting fraud')..."
              className="w-full pl-9 pr-4 py-2.5 text-sm rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 text-deep-aubergine focus:outline-none focus:ring-2 focus:ring-marigold"
            />
          </div>

          <div className="flex items-center space-x-2 text-xs text-deep-aubergine/80 shrink-0">
            <span>k:</span>
            <select
              value={k}
              onChange={(e) => setK(Number(e.target.value))}
              className="px-2 py-2 text-xs rounded-xl border border-ice-silver-dark bg-white font-medium"
            >
              <option value={3}>3</option>
              <option value={5}>5</option>
              <option value={10}>10</option>
            </select>
          </div>

          <button
            onClick={() => handleSearch()}
            disabled={loading}
            className="px-5 py-2.5 rounded-xl bg-deep-aubergine text-white hover:bg-aubergine-light text-xs font-bold shadow-sm transition-colors shrink-0"
          >
            {loading ? 'Searching...' : 'Search Policies'}
          </button>
        </div>

        {/* Preset Query Badges */}
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-[11px] text-deep-aubergine/60 font-semibold mr-1">Try:</span>
          {sampleQueries.map((sq, i) => (
            <button
              key={i}
              onClick={() => {
                setQuery(sq);
                handleSearch(sq);
              }}
              className="text-[11px] px-2.5 py-1 rounded-full bg-ice-silver hover:bg-marigold hover:text-deep-aubergine text-deep-aubergine font-medium transition-colors"
            >
              {sq}
            </button>
          ))}
        </div>
      </div>

      {/* Results List */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-deep-aubergine/70 px-1">
          <span>Showing {results.length} relevant policy {results.length === 1 ? 'clause' : 'clauses'}</span>
          <span>Ranked by Relevance (High / Medium / Low)</span>
        </div>

        {searchError && (
          <div className="p-4 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 flex items-center justify-between gap-2">
            <div className="flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-rose-700 shrink-0" />
              <span>{searchError}</span>
            </div>
            <button
              type="button"
              onClick={() => handleSearch()}
              className="px-3 py-1 rounded-lg bg-rose-700 text-white font-bold shrink-0"
            >
              Retry
            </button>
          </div>
        )}

        {loading && (
          <div className="text-center py-10 bg-white rounded-2xl border border-ice-silver-dark/40 text-xs text-deep-aubergine/70 animate-pulse">
            Searching policy knowledge base...
          </div>
        )}

        {!loading && results.map((chunk, idx) => {
          const cls = chunk.classification || classifyScoreFallback(chunk.similarity_score, scoringConfig?.classification_ranges);
          const clsMeta = getClassificationMeta(cls);
          return (
            <div
              key={chunk.id || idx}
              className="bg-white rounded-xl p-5 border border-ice-silver-dark/40 shadow-sm hover:border-marigold transition-all"
            >
              <div className="flex flex-wrap items-start justify-between gap-3 mb-2">
                <div className="flex items-center space-x-2">
                  <span className="px-2.5 py-1 rounded-lg bg-deep-aubergine text-marigold font-mono font-bold text-xs">
                    Clause {chunk.clause_ref}
                  </span>
                  <h3 className="font-bold text-deep-aubergine text-sm">{chunk.title}</h3>
                </div>

                <div className="flex items-center space-x-2">
                  <span className={`text-xs px-2.5 py-0.5 rounded-full font-bold border ${clsMeta.className}`}>
                    {clsMeta.label} Match
                  </span>
                  <span className="text-xs px-2.5 py-0.5 rounded-full font-semibold bg-ice-silver-light text-deep-aubergine border border-ice-silver-dark/40">
                    {(chunk.similarity_score * 100).toFixed(1)}%
                  </span>
                </div>
              </div>

              <p className="text-xs text-deep-aubergine/90 leading-relaxed bg-ice-silver-light/60 p-3 rounded-lg border border-ice-silver-dark/20 font-sans">
                {chunk.content}
              </p>
            </div>
          );
        })}

        {results.length === 0 && !loading && !searchError && (
          <div className="text-center py-12 bg-white rounded-2xl border border-ice-silver-dark/40 text-xs text-deep-aubergine/60">
            {!query.trim()
              ? 'Enter a situation or keyword above, or click a sample topic to search the policy handbook.'
              : 'No policy clauses met the minimum relevance threshold for this query. Try a more specific description.'}
          </div>
        )}
      </div>

    </div>
  );
}
