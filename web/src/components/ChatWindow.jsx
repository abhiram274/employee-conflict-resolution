import React, { useState, useEffect, useRef } from 'react';
import { getWebSocketUrl, uploadEvidenceFile } from '../services/api';
import VerdictPanel from './VerdictPanel';
import { Send, Sparkles, AlertCircle, RefreshCw, Bot, Shield, Paperclip, CheckCircle2, X } from 'lucide-react';

const PRESET_SCENARIOS = [
  {
    label: "Maternity Leave Discrimination",
    query: "My manager told me that I won't be considered for the tech lead promotion because I am planning to take parental leave next month."
  },
  {
    label: "Hostile Workplace Slurs",
    query: "A senior team member repeatedly posts offensive derogatory slurs and hostile jokes in our team's Slack channel."
  },
  {
    label: "Unpaid Mandatory Overtime",
    query: "As an hourly customer support specialist, I was forced to work 55 hours this week, but my supervisor refused to pay 1.5x overtime."
  },
  {
    label: "Cancelled Approved PTO",
    query: "My manager arbitrarily cancelled my pre-approved 2-week vacation only 3 days before my flight with no compensation."
  },
  {
    label: "General Work Disagreement",
    query: "My teammate prefers tabs while I prefer spaces in our code style guide, and I want to file a formal complaint."
  }
];

export default function ChatWindow({ currentEmployee }) {
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: `Hello ${currentEmployee.name.split(' ')[0]}. I am your confidential Employee Conflict Resolution Assistant.\n\nPlease describe the workplace conflict or policy concern you are facing. I will evaluate the facts, retrieve governing clauses from our handbook, and determine whether this matter qualifies for formal escalation.`
    }
  ]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [verdictData, setVerdictData] = useState(null);
  const [conversationId, setConversationId] = useState(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsConnecting, setWsConnecting] = useState(true);
  const [chatError, setChatError] = useState(null);
  const [attachedFiles, setAttachedFiles] = useState([]);
  const [uploadingFiles, setUploadingFiles] = useState(false);

  const socketRef = useRef(null);
  const messagesEndRef = useRef(null);
  const fileInputRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, statusMessage, isStreaming]);

  const connectWebSocket = () => {
    if (socketRef.current) {
      socketRef.current.onopen = null;
      socketRef.current.onclose = null;
      socketRef.current.onerror = null;
      socketRef.current.onmessage = null;
      if (socketRef.current.readyState === WebSocket.OPEN || socketRef.current.readyState === WebSocket.CONNECTING) {
        socketRef.current.close();
      }
    }
    setWsConnecting(true);
    setChatError(null);

    const wsUrl = getWebSocketUrl();
    const ws = new WebSocket(wsUrl);
    socketRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      setWsConnecting(false);
      setChatError(null);
    };

    ws.onclose = () => {
      setWsConnected(false);
      setWsConnecting(false);
      setIsProcessing(false);
      setIsStreaming(false);
    };

    ws.onerror = () => {
      setWsConnected(false);
      setWsConnecting(false);
      setIsProcessing(false);
      setIsStreaming(false);
      setChatError('Unable to reach the intake chat service. Click Reconnect to try again.');
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        if (data.type === 'status') {
          setStatusMessage(data.data);
          if (data.conversation_id) setConversationId(data.conversation_id);
        } else if (data.type === 'stream_start') {
          setIsStreaming(true);
          setStatusMessage('');
          setMessages((prev) => [...prev, { role: 'assistant', content: '' }]);
        } else if (data.type === 'token') {
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            if (last && last.role === 'assistant') {
              updated[updated.length - 1] = {
                ...last,
                content: last.content + data.data
              };
            }
            return updated;
          });
        } else if (data.type === 'stream_end') {
          setIsStreaming(false);
          setStatusMessage('');
        } else if (data.type === 'verdict') {
          setVerdictData(data);
          if (data.conversation_id) setConversationId(data.conversation_id);
          setIsStreaming(false);
          setIsProcessing(false);
          setStatusMessage('');
        } else if (data.type === 'error') {
          setIsStreaming(false);
          setIsProcessing(false);
          setStatusMessage('');
          const safeMsg =
            typeof data.data === 'string' && !data.data.includes('Traceback')
              ? data.data
              : 'We encountered a temporary issue processing your request. Please try again.';
          setChatError(safeMsg);
          setMessages((prev) => [
            ...prev,
            { role: 'assistant', content: safeMsg }
          ]);
        }
      } catch (e) {
        console.error("Failed to parse WebSocket message:", e);
      }
    };
  };

  // Connect WebSocket on mount or when currentEmployee changes
  useEffect(() => {
    setMessages([
      {
        role: 'assistant',
        content: `Hello ${currentEmployee.name.split(' ')[0]}. I am your confidential Employee Conflict Resolution Assistant.\n\nPlease describe the workplace conflict or policy concern you are facing. I will evaluate the facts, retrieve governing clauses from our handbook, and determine whether this matter qualifies for formal escalation.`
      }
    ]);
    setVerdictData(null);
    setConversationId(null);
    setAttachedFiles([]);
    setStatusMessage('');
    setIsStreaming(false);
    setIsProcessing(false);
    setChatError(null);

    connectWebSocket();

    return () => {
      const ws = socketRef.current;
      if (ws) {
        ws.onopen = null;
        ws.onclose = null;
        ws.onerror = null;
        ws.onmessage = null;
        if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
          ws.close();
        }
      }
    };
  }, [currentEmployee.id]);

  const handleSend = (textToSend = null, forceNewQuery = false) => {
    if (isProcessing || isStreaming) return;
    const rawText = (textToSend || input).trim();
    const fileLabelList = attachedFiles.map((f) => f.original_name || f.filename || String(f));
    const messageContent = rawText || (fileLabelList.length > 0 ? `Attached supporting file(s): ${fileLabelList.join(', ')}` : '');
    if (!messageContent) return;

    if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) {
      setChatError("Chat connection is currently offline. Click Reconnect to continue.");
      return;
    }
    setChatError(null);

    const isActiveContinuation =
      !forceNewQuery &&
      Boolean(
        conversationId &&
          verdictData &&
          (verdictData.is_clarifying ||
            (verdictData.verdict === 'eligible' && !verdictData.evidence_complete))
      );

    if (!isActiveContinuation) {
      setVerdictData(null);
      setConversationId(null);
    }

    // Add user message to UI
    setMessages((prev) => [...prev, { role: 'user', content: messageContent }]);
    if (!textToSend) setInput('');
    setIsProcessing(true);
    setStatusMessage('Reviewing your report against company policy...');

    // Send payload over WebSocket
    socketRef.current.send(
      JSON.stringify({
        employee_id: currentEmployee.id,
        message: messageContent,
        conversation_id: isActiveContinuation ? conversationId : null,
        new_query: !isActiveContinuation,
        files: attachedFiles
      })
    );
    setAttachedFiles([]);
  };

  const handleFileUpload = async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    setUploadingFiles(true);
    try {
      const uploaded = [];
      for (const f of files) {
        const meta = await uploadEvidenceFile(f);
        uploaded.push(meta);
      }
      setAttachedFiles((prev) => [...prev, ...uploaded]);
    } catch (err) {
      setChatError(`Evidence upload failed: ${err.message}`);
    } finally {
      setUploadingFiles(false);
      e.target.value = '';
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const resetChat = () => {
    setMessages([
      {
        role: 'assistant',
        content: `Conversation restarted. Hello ${currentEmployee.name.split(' ')[0]}, please describe your workplace issue.`
      }
    ]);
    setInput('');
    setAttachedFiles([]);
    setIsStreaming(false);
    setIsProcessing(false);
    setVerdictData(null);
    setConversationId(null);
    setStatusMessage('');
  };

  return (
    <div className="flex flex-col h-[calc(100vh-5rem)] max-w-5xl mx-auto p-4">
      {/* Top Banner / Scenario Prompts */}
      <div className="bg-white/80 backdrop-blur border border-ice-silver-dark/30 rounded-xl p-3 mb-3 shadow-sm">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center space-x-1.5 text-xs font-bold text-deep-aubergine">
            <Sparkles className="w-4 h-4 text-marigold" />
            <span>Test Benchmark Situations:</span>
          </div>
          <button
            onClick={resetChat}
            className="text-[11px] text-deep-aubergine/70 hover:text-deep-aubergine flex items-center font-medium"
          >
            <RefreshCw className="w-3 h-3 mr-1" />
            Reset Session
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {PRESET_SCENARIOS.map((scenario, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(scenario.query, true)}
              disabled={isStreaming || isProcessing}
              className="text-xs px-2.5 py-1 rounded-full bg-ice-silver-light hover:bg-marigold hover:text-deep-aubergine text-deep-aubergine font-medium transition-colors border border-ice-silver-dark/40 disabled:opacity-50"
            >
              {scenario.label}
            </button>
          ))}
        </div>
      </div>

      {/* Connection / Error Banner */}
      {(wsConnecting || !wsConnected || chatError) && (
        <div
          className={`mb-3 px-3.5 py-2.5 rounded-xl border text-xs flex items-center justify-between gap-2 ${
            chatError || (!wsConnecting && !wsConnected)
              ? 'bg-rose-50 border-rose-300 text-rose-900'
              : 'bg-ice-silver-light border-ice-silver-dark/50 text-deep-aubergine'
          }`}
        >
          <div className="flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>
              {chatError ||
                (wsConnecting
                  ? 'Connecting to conflict resolution assistant...'
                  : 'Intake chat connection closed.')}
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {!wsConnected && !wsConnecting && (
              <button
                type="button"
                onClick={connectWebSocket}
                className="px-2.5 py-1 rounded-lg bg-deep-aubergine text-marigold font-bold"
              >
                Reconnect
              </button>
            )}
            {chatError && (
              <button
                type="button"
                onClick={() => setChatError(null)}
                className="p-0.5 text-rose-700 hover:text-rose-900"
                title="Dismiss"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Main Messages Scroll Container */}
      <div className="flex-1 overflow-y-auto bg-ice-silver/60 rounded-2xl border border-ice-silver-dark/50 p-4 sm:p-6 shadow-inner space-y-4">
        {messages.map((msg, index) => {
          const isUser = msg.role === 'user';
          return (
            <div
              key={index}
              className={`flex items-start gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
            >
              {!isUser && (
                <div className="w-8 h-8 rounded-full bg-deep-aubergine text-marigold flex items-center justify-center shrink-0 shadow-sm mt-1">
                  <Bot className="w-4 h-4" />
                </div>
              )}

              <div
                className={`max-w-[85%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm transition-all ${
                  isUser
                    ? 'bg-deep-aubergine text-white rounded-tr-none'
                    : 'bg-white text-deep-aubergine border border-ice-silver-dark/40 rounded-tl-none'
                }`}
              >
                <div className="whitespace-pre-wrap">{msg.content}</div>
              </div>

              {isUser && (
                <div className="w-8 h-8 rounded-full bg-marigold text-deep-aubergine flex items-center justify-center shrink-0 shadow-sm mt-1 font-bold text-xs">
                  {currentEmployee.name.charAt(0)}
                </div>
              )}
            </div>
          );
        })}

        {/* Dynamic Status / Typing Indicator */}
        {statusMessage && (
          <div className="flex items-center space-x-2 text-xs text-deep-aubergine/70 animate-pulse pl-11">
            <div className="flex space-x-1">
              <span className="w-1.5 h-1.5 rounded-full bg-marigold animate-bounce"></span>
              <span className="w-1.5 h-1.5 rounded-full bg-marigold animate-bounce [animation-delay:0.2s]"></span>
              <span className="w-1.5 h-1.5 rounded-full bg-marigold animate-bounce [animation-delay:0.4s]"></span>
            </div>
            <span>{statusMessage}</span>
          </div>
        )}

        {/* Phase 3: "What We've Recorded So Far" Summary Card */}
        {verdictData && verdictData.verdict === 'eligible' && (
          <div className="bg-white/95 rounded-xl border border-ice-silver-dark/60 p-4 shadow-sm text-xs space-y-2">
            <div className="flex items-center justify-between font-bold text-deep-aubergine border-b border-ice-silver-dark/30 pb-2">
              <span className="flex items-center">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 mr-1.5" />
                Live Intake Record: What We've Recorded So Far
              </span>
              <span className="text-[10px] bg-ice-silver px-2 py-0.5 rounded text-deep-aubergine/70 font-mono">
                Auto-Updating Intake Summary
              </span>
            </div>
            
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] text-deep-aubergine/90 pt-1">
              <div>
                <strong>Category: </strong>
                <span>{verdictData.category || 'Formal Policy Grievance'}</span>
              </div>
              <div>
                <strong>Assessed Severity: </strong>
                <span className="font-semibold uppercase text-deep-aubergine">{verdictData.severity || 'Moderate'}</span>
              </div>
              <div>
                <strong>Key Incident Dates: </strong>
                <span>{verdictData.evidence?.dates || verdictData.extracted_facts?.when || 'Not specified'}</span>
              </div>
              <div>
                <strong>Involved Party / Setting: </strong>
                <span>{verdictData.extracted_facts?.who || 'Unspecified'} · {verdictData.extracted_facts?.where || 'Workplace'}</span>
              </div>
              <div>
                <strong>Witnesses Identified: </strong>
                <span>{verdictData.evidence?.witnesses || 'None named'}</span>
              </div>
              <div>
                <strong>Written Records: </strong>
                <span>{verdictData.evidence?.written_records || 'None mentioned'}</span>
              </div>
              <div>
                <strong>Prior Reports: </strong>
                <span>{verdictData.evidence?.prior_reports || 'Not specified'}</span>
              </div>
              <div>
                <strong>Desired Remedy: </strong>
                <span>{verdictData.evidence?.desired_outcome || 'Resolution requested'}</span>
              </div>
            </div>

            {verdictData.evidence?.files && verdictData.evidence.files.length > 0 && (
              <div className="pt-2 border-t border-ice-silver-dark/20 text-[11px]">
                <strong>Uploaded Evidence Attachments: </strong>
                <span className="font-mono text-emerald-800">
                  {verdictData.evidence.files
                    .map((f) => (typeof f === 'object' ? `${f.original_name} (${Math.max(1, Math.round((f.size_bytes || 0) / 1024))} KB)` : f))
                    .join(', ')}
                </span>
              </div>
            )}
          </div>
        )}

        {/* Render Verdict Panel if a decision was issued */}
        {verdictData && !verdictData.is_clarifying && (
          <VerdictPanel
            verdictData={verdictData}
            employeeId={currentEmployee.id}
            conversationId={conversationId}
          />
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Form Bar with File Upload Support */}
      <div className="mt-3 bg-white rounded-2xl border border-ice-silver-dark/50 shadow-sm p-2 flex items-center gap-2">
        <input
          type="file"
          ref={fileInputRef}
          onChange={handleFileUpload}
          multiple
          className="hidden"
        />

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          title="Attach documentation or screenshot"
          className="p-2 text-deep-aubergine/60 hover:text-deep-aubergine hover:bg-ice-silver-light rounded-xl transition-colors"
        >
          <Paperclip className="w-4 h-4 text-deep-aubergine" />
        </button>

        {attachedFiles.length > 0 && (
          <div className="flex flex-wrap items-center gap-1 bg-ice-silver px-2 py-1 rounded-lg text-[11px] text-deep-aubergine font-mono">
            {attachedFiles.map((f, idx) => (
              <span key={f.id || idx} className="inline-flex items-center bg-white px-1.5 py-0.5 rounded border border-ice-silver-dark/40">
                {f.original_name || f.filename || f}
                <button
                  type="button"
                  onClick={() => setAttachedFiles((prev) => prev.filter((_, i) => i !== idx))}
                  className="ml-1 text-deep-aubergine/60 hover:text-rose-700"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}
        {uploadingFiles && (
          <span className="text-[11px] text-deep-aubergine/70 font-medium px-2">Uploading...</span>
        )}

        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Describe what occurred, who was involved, or answer evidence checklist..."
          rows={1}
          disabled={isStreaming || isProcessing}
          className="flex-1 resize-none bg-transparent px-2 py-2 text-sm text-deep-aubergine placeholder:text-deep-aubergine/40 focus:outline-none focus:ring-0"
        />

        <button
          onClick={() => handleSend()}
          disabled={(!input.trim() && attachedFiles.length === 0) || isStreaming || isProcessing}
          className="p-2.5 rounded-xl bg-deep-aubergine text-white hover:bg-aubergine-light disabled:opacity-40 transition-colors focus:outline-none focus:ring-2 focus:ring-marigold shrink-0"
        >
          <Send className="w-4 h-4 text-marigold" />
        </button>
      </div>

      <div className="flex items-center justify-between text-[11px] text-deep-aubergine/60 mt-1.5 px-2">
        <span className="flex items-center">
          <Shield className="w-3 h-3 text-marigold mr-1" />
          Every determination is strictly grounded in active company policy clauses.
        </span>
        <span>Press Enter to send</span>
      </div>
    </div>
  );
}
