import React, { useState, useEffect, useRef } from 'react';
import {
  getWebSocketUrl,
  uploadEvidenceFile,
  fetchMyConversations,
  fetchConversationById,
  deleteConversation
} from '../services/api';
import VerdictPanel from './VerdictPanel';
import {
  Send,
  Sparkles,
  AlertCircle,
  Bot,
  Shield,
  Paperclip,
  CheckCircle2,
  X,
  Plus,
  Search,
  MessageSquareText,
  Trash2,
  Mic,
  MicOff,
  Square
} from 'lucide-react';

const PRESET_SCENARIOS = [
  {
    label: 'Parental Leave Discrimination',
    query: "My manager told me that I won't be considered for the tech lead promotion because I am planning to take parental leave next month."
  },
  {
    label: 'Hostile Workplace Slurs',
    query: "A senior team member repeatedly posts offensive derogatory slurs and hostile jokes in our team's Slack channel."
  },
  {
    label: 'Unpaid Overtime',
    query: "As an hourly customer support specialist, I was forced to work 55 hours this week, but my supervisor refused to pay 1.5x overtime."
  },
  {
    label: 'Cancelled Approved PTO',
    query: "My manager arbitrarily cancelled my pre-approved 2-week vacation only 3 days before my flight with no compensation."
  },
  {
    label: 'Code Style Disagreement',
    query: "My teammate prefers tabs while I prefer spaces in our code style guide, and I want to file a formal complaint."
  }
];

function renderFormattedMessage(text) {
  if (!text) return null;
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-bold">
          {part.slice(2, -2).trim()}
        </strong>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function ChatWindow({ currentEmployee, initialConversationId = null }) {
  const welcomeMsg = {
    role: 'assistant',
    content: `Hello ${currentEmployee.name.split(' ')[0]}. I am your confidential Employee Conflict Resolution Assistant.\n\nDescribe the workplace concern you are facing. I will evaluate the facts, retrieve governing policy clauses, and determine whether it qualifies for formal HR escalation.`
  };

  const [messages, setMessages] = useState([welcomeMsg]);
  const [conversations, setConversations] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [loadingHistory, setLoadingHistory] = useState(true);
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
  const [isListening, setIsListening] = useState(false);
  const [voiceInterim, setVoiceInterim] = useState('');
  const [voiceError, setVoiceError] = useState(null);

  const socketRef = useRef(null);
  const messagesEndRef = useRef(null);
  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);
  const voiceBaseInputRef = useRef('');

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, statusMessage, isStreaming]);

  const loadConversations = async () => {
    setLoadingHistory(true);
    try {
      const data = await fetchMyConversations();
      setConversations(data.conversations || []);
    } catch {
      // Keep quiet on initial empty state
    } finally {
      setLoadingHistory(false);
    }
  };

  const openSavedConversation = async (convId) => {
    if (!convId) return;
    setChatError(null);
    try {
      const data = await fetchConversationById(convId);
      setConversationId(data.id);
      const transcript = Array.isArray(data.transcript) && data.transcript.length > 0
        ? data.transcript
        : [welcomeMsg];
      setMessages(transcript);
      if (data.ticket_id) {
        setVerdictData({ verdict: 'eligible', ticket_id: data.ticket_id, is_clarifying: false, can_submit_ticket: false });
      } else if (data.can_submit_ticket) {
        setVerdictData({
          verdict: 'eligible',
          ticket_id: null,
          is_clarifying: false,
          can_submit_ticket: true,
          awaiting_ticket_confirmation: true,
          category: data.category,
          severity: data.severity,
          final_summary: data.final_summary,
        });
      } else {
        setVerdictData(null);
      }
    } catch (err) {
      setChatError(err.message || 'Unable to load conversation.');
    }
  };

  const handleDeleteConversation = async (e, convId) => {
    e.stopPropagation();
    try {
      await deleteConversation(convId);
      if (conversationId === convId) {
        startNewConversation();
      }
      await loadConversations();
    } catch (err) {
      setChatError(err.message || 'Failed to delete conversation.');
    }
  };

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

    const ws = new WebSocket(getWebSocketUrl());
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
          loadConversations();
        } else if (data.type === 'error') {
          setIsStreaming(false);
          setIsProcessing(false);
          setStatusMessage('');
          const safeMsg =
            typeof data.data === 'string' && !data.data.includes('Traceback')
              ? data.data
              : 'We encountered a temporary issue processing your request. Please try again.';
          setChatError(safeMsg);
          setMessages((prev) => [...prev, { role: 'assistant', content: safeMsg }]);
        }
      } catch {
        // Ignore malformed frame safely without leaking internals
      }
    };
  };

  useEffect(() => {
    setMessages([welcomeMsg]);
    setVerdictData(null);
    setConversationId(null);
    setAttachedFiles([]);
    setStatusMessage('');
    setIsStreaming(false);
    setIsProcessing(false);
    setChatError(null);
    connectWebSocket();
    loadConversations();
    if (initialConversationId) {
      openSavedConversation(initialConversationId);
    }

    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // Ignore stop errors on unmount
        }
        recognitionRef.current = null;
      }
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

  useEffect(() => {
    if (initialConversationId && initialConversationId !== conversationId) {
      openSavedConversation(initialConversationId);
    }
  }, [initialConversationId]);

  const stopVoiceInput = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // Ignore stop errors
      }
      recognitionRef.current = null;
    }
    setIsListening(false);
    setVoiceInterim('');
  };

  const startVoiceInput = () => {
    setVoiceError(null);
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setVoiceError('Voice input is not supported in this browser. Please use Chrome, Edge, or Safari.');
      return;
    }
    if (recognitionRef.current) {
      stopVoiceInput();
    }
    try {
      voiceBaseInputRef.current = input.trim();
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';

      recognition.onstart = () => {
        setIsListening(true);
        setVoiceError(null);
      };

      recognition.onresult = (event) => {
        let finalAll = '';
        let interimAll = '';
        for (let i = 0; i < event.results.length; i += 1) {
          const transcript = (event.results[i][0]?.transcript || '').trim();
          if (!transcript) continue;
          if (event.results[i].isFinal) {
            finalAll += (finalAll ? ' ' : '') + transcript;
          } else {
            interimAll += (interimAll ? ' ' : '') + transcript;
          }
        }
        setVoiceInterim(interimAll);
        const combined = [voiceBaseInputRef.current, finalAll, interimAll]
          .filter(Boolean)
          .join(' ')
          .trim();
        setInput(combined);
      };

      recognition.onerror = (event) => {
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          setVoiceError('Microphone access was denied. Please allow microphone permission in your browser.');
        } else if (event.error === 'no-speech') {
          setVoiceError('No speech detected. Try speaking closer to your microphone.');
        } else if (event.error !== 'aborted') {
          setVoiceError(`Voice input error: ${event.error}`);
        }
        setIsListening(false);
        setVoiceInterim('');
      };

      recognition.onend = () => {
        setIsListening(false);
        setVoiceInterim('');
        recognitionRef.current = null;
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch {
      setVoiceError('Unable to start microphone recording.');
      setIsListening(false);
    }
  };

  const toggleVoiceInput = () => {
    if (isListening) {
      stopVoiceInput();
    } else {
      startVoiceInput();
    }
  };

  const startNewConversation = () => {
    stopVoiceInput();
    setVoiceError(null);
    setMessages([welcomeMsg]);
    setInput('');
    setAttachedFiles([]);
    setIsStreaming(false);
    setIsProcessing(false);
    setVerdictData(null);
    setConversationId(null);
    setStatusMessage('');
    setChatError(null);
  };

  const handleSend = (textToSend = null, forceNewQuery = false) => {
    if (isProcessing || isStreaming) return;
    if (isListening) stopVoiceInput();
    const rawText = (textToSend || input).trim();
    const fileLabelList = attachedFiles.map((f) => f.original_name || f.filename || String(f));
    const messageContent = rawText || (fileLabelList.length > 0 ? `Attached supporting file(s): ${fileLabelList.join(', ')}` : '');
    if (!messageContent) return;

    if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) {
      setChatError('Chat connection is offline. Click Reconnect to continue.');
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

    if (!isActiveContinuation && forceNewQuery) {
      setVerdictData(null);
      setConversationId(null);
    }

    setMessages((prev) => [...prev, { role: 'user', content: messageContent }]);
    if (!textToSend) setInput('');
    setIsProcessing(true);
    setStatusMessage('Reviewing your concern against company policy...');

    socketRef.current.send(
      JSON.stringify({
        employee_id: currentEmployee.id,
        message: messageContent,
        conversation_id: isActiveContinuation ? conversationId : (forceNewQuery ? null : conversationId),
        new_query: forceNewQuery ? true : !conversationId,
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

  const filteredConversations = conversations.filter((c) => {
    if (!searchTerm.trim()) return true;
    const q = searchTerm.toLowerCase();
    return (c.title || '').toLowerCase().includes(q) || (c.ticket_id || '').toLowerCase().includes(q);
  });

  return (
    <div className="max-w-screen-2xl mx-auto p-3 sm:p-5 h-[calc(100vh-4.5rem)] grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* LEFT SIDEBAR: Persistent Personal Chat History */}
      <aside className="lg:col-span-3 soft-card rounded-3xl p-4 flex flex-col overflow-hidden">
        <button
          type="button"
          onClick={startNewConversation}
          className="w-full py-2.5 px-4 rounded-2xl bg-espresso text-cream-light hover:bg-soft-plum text-xs font-bold shadow-soft-card transition-all flex items-center justify-center gap-2 mb-3"
        >
          <Plus className="w-4 h-4 text-soft-peach" />
          <span>New Conversation</span>
        </button>

        <div className="relative mb-3">
          <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-espresso-soft" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search saved chats..."
            className="w-full pl-8 pr-3 py-2 rounded-xl bg-warm-cream/80 border border-cream-dark text-xs text-espresso placeholder:text-espresso-soft/50 focus:outline-none focus:ring-2 focus:ring-soft-plum/30"
          />
        </div>

        <div className="text-[10px] font-bold uppercase tracking-wider text-espresso-soft px-1 mb-2">
          Your Saved History ({filteredConversations.length})
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
          {loadingHistory && (
            <div className="text-xs text-espresso-soft p-3 animate-pulse">Loading your history...</div>
          )}

          {!loadingHistory && filteredConversations.length === 0 && (
            <div className="rounded-2xl p-4 bg-warm-cream/60 text-center text-[11px] text-espresso-soft space-y-1">
              <MessageSquareText className="w-5 h-5 text-lavender-accent mx-auto" />
              <div>No saved chats yet</div>
            </div>
          )}

          {filteredConversations.map((c) => {
            const active = c.id === conversationId;
            return (
              <div
                key={c.id}
                onClick={() => openSavedConversation(c.id)}
                className={`group cursor-pointer rounded-2xl p-3 border transition-all flex items-start justify-between gap-2 ${
                  active
                    ? 'bg-pastel-lavender/75 border-lavender-accent/60 shadow-soft-card'
                    : 'bg-warm-cream/55 border-transparent hover:bg-peach-light/60 hover:border-soft-peach'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-bold text-espresso truncate">{c.title}</div>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1">
                    {c.ticket_id && (
                      <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-sage-light text-sage-deep border border-muted-sage">
                        {c.ticket_id}
                      </span>
                    )}
                    <span className="text-[10px] text-espresso-soft">
                      {c.updated_at ? new Date(c.updated_at).toLocaleDateString() : ''}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(e) => handleDeleteConversation(e, c.id)}
                  title="Delete conversation"
                  className="opacity-0 group-hover:opacity-100 p-1 rounded-lg text-espresso-soft hover:text-rose-700 hover:bg-rose-50 transition-all"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })}
        </div>

        <div className="mt-3 pt-3 border-t border-cream-dark/60 text-[10px] text-espresso-soft flex items-center gap-1.5">
          <Shield className="w-3 h-3 text-sage-deep shrink-0" />
          <span>Private strictly to {currentEmployee.name.split(' ')[0]}</span>
        </div>
      </aside>

      {/* MAIN CHAT PANEL */}
      <div className="lg:col-span-9 flex flex-col soft-card rounded-3xl p-4 overflow-hidden">
        {/* Preset Scenarios */}
        <div className="flex flex-wrap items-center gap-1.5 pb-3 mb-3 border-b border-cream-dark/60">
          <span className="inline-flex items-center gap-1 text-[11px] font-bold text-soft-plum mr-1">
            <Sparkles className="w-3.5 h-3.5 text-peach-accent" />
            Quick Prompts:
          </span>
          {PRESET_SCENARIOS.map((s, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(s.query, true)}
              disabled={isStreaming || isProcessing}
              className="text-[11px] px-3 py-1 rounded-full bg-warm-cream hover:bg-peach-light border border-cream-dark text-espresso font-medium transition-colors disabled:opacity-50"
            >
              {s.label}
            </button>
          ))}
        </div>

        {/* Connection Banner */}
        {(wsConnecting || !wsConnected || chatError) && (
          <div
            className={`mb-3 px-4 py-2.5 rounded-2xl border text-xs flex items-center justify-between gap-2 ${
              chatError || (!wsConnecting && !wsConnected)
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-lavender-light border-pastel-lavender text-soft-plum'
            }`}
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{chatError || (wsConnecting ? 'Connecting to Employee Conflict Resolution assistant...' : 'Connection paused.')}</span>
            </div>
            <div className="flex items-center gap-2">
              {!wsConnected && !wsConnecting && (
                <button onClick={connectWebSocket} className="px-3 py-1 rounded-xl bg-espresso text-cream-light font-bold">
                  Reconnect
                </button>
              )}
              {chatError && (
                <button onClick={() => setChatError(null)} className="p-0.5"><X className="w-3.5 h-3.5" /></button>
              )}
            </div>
          </div>
        )}

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-2 sm:px-4 space-y-4">
          {messages.map((msg, index) => {
            const isUser = msg.role === 'user';
            return (
              <div key={index} className={`flex items-start gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
                {!isUser && (
                  <div className="w-8 h-8 rounded-full bg-pastel-lavender border border-lavender-accent/40 text-soft-plum flex items-center justify-center shrink-0 mt-1 shadow-sm">
                    <Bot className="w-4 h-4" />
                  </div>
                )}
                <div
                  className={`max-w-[85%] sm:max-w-[75%] rounded-3xl px-4 py-3 text-sm leading-relaxed shadow-soft-card ${
                    isUser
                      ? 'bg-espresso text-cream-light rounded-tr-md'
                      : 'bg-warm-cream/90 text-espresso border border-cream-dark/80 rounded-tl-md'
                  }`}
                >
                  <div className="whitespace-pre-wrap">{renderFormattedMessage(msg.content)}</div>
                </div>
                {isUser && (
                  <div className="w-8 h-8 rounded-full bg-soft-peach border border-peach-accent/50 text-espresso font-bold text-xs flex items-center justify-center shrink-0 mt-1 shadow-sm">
                    {currentEmployee.name.charAt(0)}
                  </div>
                )}
              </div>
            );
          })}

          {statusMessage && (
            <div className="flex items-center gap-2 text-xs text-soft-plum pl-11">
              <span className="flex gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-peach-accent animate-bounce" />
                <span className="w-1.5 h-1.5 rounded-full bg-lavender-accent animate-bounce [animation-delay:0.15s]" />
                <span className="w-1.5 h-1.5 rounded-full bg-muted-sage animate-bounce [animation-delay:0.3s]" />
              </span>
              <span>{statusMessage}</span>
            </div>
          )}

          {verdictData && !verdictData.is_clarifying && (verdictData.retrieved_chunks || verdictData.can_submit_ticket) && (
            <VerdictPanel
              verdictData={verdictData}
              employeeId={currentEmployee.id}
              conversationId={conversationId}
              onTicketSubmitted={(res) => {
                setVerdictData((prev) => ({
                  ...(prev || { verdict: 'eligible', is_clarifying: false }),
                  ticket_id: res.ticket_id,
                  sla_deadline: res.sla_deadline,
                  sla_hours: res.sla_hours,
                  can_submit_ticket: false,
                  awaiting_ticket_confirmation: false,
                }));
                if (res.ticket_id) {
                  setMessages((prev) => [
                    ...prev,
                    {
                      role: 'assistant',
                      content: `Your HR ticket **${res.ticket_id}** has been submitted to HR for review.`,
                    },
                  ]);
                }
                loadConversations();
              }}
            />
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Voice Bar (active when listening or showing voice status) */}
        {(isListening || voiceInterim || voiceError) && (
          <div
            className={`mt-2 w-full max-w-2xl mx-auto rounded-full border px-4 py-2 text-xs flex flex-wrap items-center justify-between gap-2 transition-all shadow-sm ${
              voiceError
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-lavender-light/90 border-pastel-lavender text-espresso'
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0 flex-1">
              {isListening ? (
                <span className="flex items-center gap-1 shrink-0" aria-hidden="true">
                  <span className="w-1.5 h-3 rounded-full bg-rose-600 animate-pulse" />
                  <span className="w-1.5 h-5 rounded-full bg-rose-600 animate-pulse [animation-delay:0.15s]" />
                  <span className="w-1.5 h-3.5 rounded-full bg-rose-600 animate-pulse [animation-delay:0.3s]" />
                </span>
              ) : (
                <MicOff className="w-4 h-4 text-rose-600 shrink-0" />
              )}
              <div className="min-w-0 flex-1">
                {voiceError ? (
                  <span className="font-medium">{voiceError}</span>
                ) : (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-bold text-soft-plum">Listening:</span>
                    <span className="italic text-espresso/80 truncate">
                      {voiceInterim || input || 'Speak your concern clearly into your microphone...'}
                    </span>
                  </div>
                )}
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {isListening && input.trim() && (
                <button
                  type="button"
                  onClick={() => {
                    const text = input.trim();
                    stopVoiceInput();
                    if (text) {
                      setInput('');
                      handleSend(text);
                    }
                  }}
                  className="px-2.5 py-1 rounded-xl bg-espresso text-cream-light font-bold hover:bg-soft-plum transition-colors flex items-center gap-1"
                >
                  <Send className="w-3 h-3 text-soft-peach" />
                  <span>Send Voice</span>
                </button>
              )}
              {isListening && (
                <button
                  type="button"
                  onClick={stopVoiceInput}
                  className="px-2.5 py-1 rounded-xl bg-rose-600 text-white font-bold hover:bg-rose-700 transition-colors flex items-center gap-1"
                >
                  <Square className="w-3 h-3 fill-current" />
                  <span>Stop</span>
                </button>
              )}
              {voiceError && (
                <button
                  type="button"
                  onClick={() => setVoiceError(null)}
                  className="p-1 rounded-lg hover:bg-rose-100"
                  title="Dismiss"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>
        )}

        {/* Attached files pill row (kept outside input pill so pill stays compact) */}
        {(attachedFiles.length > 0 || uploadingFiles) && (
          <div className="mt-2 w-full max-w-2xl mx-auto flex flex-wrap items-center gap-1.5 px-2">
            {attachedFiles.map((f, idx) => (
              <span key={f.id || idx} className="inline-flex items-center gap-1 bg-cream-light px-2.5 py-1 rounded-full border border-cream-dark text-[11px] font-mono text-espresso">
                {f.original_name || f.filename}
                <button type="button" onClick={() => setAttachedFiles((prev) => prev.filter((_, i) => i !== idx))}>
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
            {uploadingFiles && <span className="text-[11px] text-soft-plum px-1">Uploading...</span>}
          </div>
        )}

        {/* Input Bar (centered compact pill) */}
        <div className="mt-3 w-full max-w-2xl mx-auto bg-warm-cream/90 rounded-full border border-cream-dark px-2.5 py-1.5 flex items-center gap-1.5 shadow-soft-card">
          <input type="file" ref={fileInputRef} onChange={handleFileUpload} multiple className="hidden" />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            title="Attach evidence file (.pdf, .png, .jpg, .txt, .docx)"
            className="w-8 h-8 rounded-full flex items-center justify-center text-soft-plum hover:bg-cream-light transition-colors shrink-0"
          >
            <Plus className="w-4 h-4" />
          </button>

          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Describe what happened or ask a question..."
            rows={1}
            disabled={isStreaming || isProcessing}
            className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-espresso placeholder:text-espresso-soft/55 focus:outline-none leading-5"
          />

          <button
            type="button"
            onClick={toggleVoiceInput}
            disabled={isStreaming || isProcessing}
            title={isListening ? 'Stop voice input' : 'Speak your concern (Voice Input)'}
            className={`w-8 h-8 rounded-full flex items-center justify-center transition-colors shrink-0 ${
              isListening
                ? 'bg-rose-600 text-white animate-pulse shadow-sm'
                : 'text-soft-plum hover:bg-cream-light disabled:opacity-40'
            }`}
          >
            {isListening ? <Square className="w-3.5 h-3.5 fill-current" /> : <Mic className="w-4 h-4" />}
          </button>

          <button
            onClick={() => handleSend()}
            disabled={(!input.trim() && attachedFiles.length === 0) || isStreaming || isProcessing}
            className="w-8 h-8 rounded-full flex items-center justify-center bg-espresso text-cream-light hover:bg-soft-plum disabled:opacity-40 transition-colors shrink-0 shadow-sm"
            title="Send message"
          >
            <Send className="w-3.5 h-3.5 text-soft-peach" />
          </button>
        </div>
      </div>
    </div>
  );
}
