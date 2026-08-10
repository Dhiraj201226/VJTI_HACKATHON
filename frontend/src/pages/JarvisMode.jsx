import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { executeJarvisCommand, uploadJarvisDocument, getSystemStatus } from '../api/client';
import { MicrophoneIcon, PaperAirplaneIcon, DocumentTextIcon, ArrowPathIcon, SpeakerWaveIcon, SpeakerXMarkIcon, PaperClipIcon } from '@heroicons/react/24/outline';
import { SparklesIcon } from '@heroicons/react/24/solid';

export default function JarvisMode({ draftState, setDraftState }) {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [loadingCount, setLoadingCount] = useState(1);
  const [totalGRs, setTotalGRs] = useState(5124);
  const [messages, setMessages] = useState([
    { role: 'assistant', text: "Hello. I am J.A.R.V.I.S. I can summarize policy data, draft Government Resolutions autonomously, or analyze uploaded documents. What do you need?" }
  ]);
  
  // State for Context, Settings and Uploads
  const [jarvisContext, setJarvisContext] = useState({});
  const [handsFree, setHandsFree] = useState(false);
  const [speakResponses, setSpeakResponses] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadedFile, setUploadedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  
  const endOfMessagesRef = useRef(null);
  const recognitionRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    endOfMessagesRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading, uploadedFile]);

  // Fetch actual GR count on mount
  useEffect(() => {
    getSystemStatus().then(data => {
        if (data && data.points) {
            // Assume average 2.7 chunks per GR
            const grs = Math.max(1, Math.floor(data.points / 2.7));
            setTotalGRs(grs);
        }
    });
  }, []);

  // Loading Counter Effect
  useEffect(() => {
    let interval;
    if (isLoading) {
      setLoadingCount(1);
      interval = setInterval(() => {
        setLoadingCount(prev => {
          if (prev >= totalGRs) return totalGRs;
          return prev + Math.floor(Math.random() * 50) + 15;
        });
      }, 50);
    }
    return () => clearInterval(interval);
  }, [isLoading, totalGRs]);

  const speakText = (text) => {
    if (!speakResponses || !text) return;
    
    // Clear any stuck utterances
    window.speechSynthesis.cancel();
    
    const cleanText = text.replace(/[#*_~`>|[\]]/g, '').replace(/-/g, ' ');
    const utterance = new SpeechSynthesisUtterance(cleanText);
    
    const setVoiceAndSpeak = () => {
        const voices = window.speechSynthesis.getVoices();
        const preferredVoice = voices.find(v => v.lang.includes('en-IN') || v.lang.includes('en-GB') || v.lang.includes('en-US'));
        if (preferredVoice) utterance.voice = preferredVoice;
        utterance.rate = 1.05;
        window.speechSynthesis.speak(utterance);
    };

    if (window.speechSynthesis.getVoices().length === 0) {
        window.speechSynthesis.addEventListener('voiceschanged', setVoiceAndSpeak, { once: true });
        // Fallback if event doesn't fire
        setTimeout(setVoiceAndSpeak, 500);
    } else {
        setVoiceAndSpeak();
    }
  };

  const toggleListen = () => {
    if (isListening) {
        recognitionRef.current?.stop();
        return;
    }
    
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Your browser does not support the Web Speech API.");
      return;
    }
    
    const recognition = new SpeechRecognition();
    recognitionRef.current = recognition;
    recognition.lang = 'en-IN'; 
    recognition.continuous = false;
    
    recognition.onstart = () => setIsListening(true);
    
    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setPrompt(prev => {
          const newPrompt = prev ? prev + ' ' + transcript : transcript;
          return newPrompt;
      });
    };
    
    recognition.onerror = (event) => {
      console.error("Speech recognition error", event.error);
      setIsListening(false);
    };
    
    recognition.onend = () => {
      setIsListening(false);
      if (handsFree) {
          setTimeout(() => {
              const sendBtn = document.getElementById('jarvis-send-btn');
              if (sendBtn && !sendBtn.disabled) sendBtn.click();
          }, 1000);
      }
    };
    
    recognition.start();
  };

  const handleFileUpload = async (file) => {
    if (!file) return;
    if (file.type !== 'application/pdf') {
        alert("Only PDF files are supported currently.");
        return;
    }
    
    setIsUploading(true);
    setUploadedFile({ name: file.name, status: 'uploading' });
    
    try {
        const response = await uploadJarvisDocument(file);
        setUploadedFile({ name: file.name, status: 'ready' });
        setJarvisContext(prev => ({ ...prev, uploaded_document_text: response.text }));
    } catch (err) {
        console.error("Upload failed", err);
        setUploadedFile(null);
        alert("Failed to upload and parse document.");
    } finally {
        setIsUploading(false);
    }
  };

  const onDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };
  const onDragLeave = () => setIsDragging(false);
  const onDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    const files = e.dataTransfer.files;
    if (files && files.length > 0) {
        handleFileUpload(files[0]);
    }
  };

  const handleSend = async (e, directMessage = null) => {
    e?.preventDefault();
    const userMessage = directMessage || prompt.trim();
    if (!userMessage || isLoading) return;
    
    if (!directMessage) setPrompt('');
    
    setMessages(prev => [...prev, { role: 'user', text: userMessage }]);
    setIsLoading(true);
    window.speechSynthesis.cancel();
    
    try {
      const history = messages.slice(-6).map(m => ({
          role: m.role,
          text: m.text || (m.intent === 'DRAFT' ? 'Generated Draft PDF' : '')
      }));
      
      const currentRole = localStorage.getItem('userRole') || 'Desk Officer';
      const requestContext = { ...jarvisContext, user_role: currentRole };
      const response = await executeJarvisCommand(userMessage, requestContext, history);
      
      setMessages(prev => [
        ...prev, 
        { 
          role: 'assistant', 
          intent: response.intent,
          text: response.text_response,
          pdf: response.final_pdf_url,
          actions: response.actions_summary,
          context: response.context
        }
      ]);
      
      // Update Context State, preserving uploaded document if it exists unless explicitly cleared
      let newContext = response.context || {};
      if (jarvisContext.uploaded_document_text && !newContext.uploaded_document_text) {
          newContext.uploaded_document_text = jarvisContext.uploaded_document_text;
      }
      setJarvisContext(newContext);
      
      if (response.text_response) {
          speakText(response.text_response);
      } else if (response.intent === 'DRAFT' || response.intent === 'AMEND') {
          speakText("I have completed drafting the resolution. The document is ready for download.");
      }
      
    } catch (err) {
      console.error(err);
      let errMsg = "I encountered an error while executing protocols. Please try again.";
      
      // Extract specific backend errors to help the user debug
      if (err.response?.data?.detail?.message) {
          errMsg = `Protocol Failure: ${err.response.data.detail.message}`;
      } else if (typeof err.response?.data?.detail === 'string') {
          errMsg = `Protocol Failure: ${err.response.data.detail}`;
      } else if (err.message) {
          errMsg = `System Error: ${err.message}`;
      }

      setMessages(prev => [
        ...prev,
        { role: 'assistant', text: errMsg, error: true }
      ]);
      speakText("I encountered a system error.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div 
        className={`h-[85vh] flex flex-col bg-surface-container-low/80 backdrop-blur-md text-on-surface rounded-xl overflow-hidden shadow-2xl border ${isDragging ? 'border-primary border-2 border-dashed' : 'border-outline-variant'} relative transition-all`}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
    >
      {/* HUD Header */}
      <div className="p-4 border-b border-outline-variant bg-surface-container-lowest/50 flex items-center justify-between backdrop-blur-sm">
        <div className="flex items-center gap-3">
          <div className="w-3 h-3 bg-blue-500 rounded-full animate-pulse shadow-[0_0_10px_rgba(59,130,246,0.8)]"></div>
          <h2 className="font-bold text-xl tracking-widest text-primary">J.A.R.V.I.S <span className="text-xs text-on-surface-variant tracking-normal ml-2">v3.0 HUD</span></h2>
        </div>
        
        {/* Settings Toggles */}
        <div className="flex items-center gap-4 text-sm">
            <label className="flex items-center gap-2 cursor-pointer hover:text-primary text-on-surface-variant transition-colors">
                <input type="checkbox" checked={handsFree} onChange={(e) => setHandsFree(e.target.checked)} className="rounded border-outline bg-surface-container text-primary focus:ring-primary focus:ring-offset-surface" />
                Hands-Free Mode
            </label>
            <button onClick={() => setSpeakResponses(!speakResponses)} className="text-on-surface-variant hover:text-primary transition-colors p-1" title="Toggle Voice Output">
                {speakResponses ? <SpeakerWaveIcon className="w-5 h-5" /> : <SpeakerXMarkIcon className="w-5 h-5" />}
            </button>
            <button 
                onClick={() => {
                    setMessages([{ role: 'assistant', text: "Hello. I am J.A.R.V.I.S. I can summarize policy data, draft Government Resolutions autonomously, or analyze uploaded documents. What do you need?" }]);
                    setJarvisContext({});
                    setUploadedFile(null);
                    setPrompt('');
                }} 
                className="text-on-surface-variant hover:text-red-400 transition-colors p-1 ml-2 border-l border-outline-variant pl-4" 
                title="Clear Chat & Context"
            >
                <ArrowPathIcon className="w-5 h-5" />
            </button>
        </div>
      </div>
      
      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6 sidebar-scroll">
        {messages.map((msg, idx) => (
          <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[80%] rounded-2xl p-4 shadow-sm backdrop-blur-sm ${msg.role === 'user' ? 'bg-primary-container text-on-primary-container rounded-br-none border border-primary/20' : 'bg-surface-container-high/80 text-on-surface border border-outline-variant rounded-bl-none'}`}>
              
              {msg.role === 'assistant' && idx > 0 && (
                <div className="flex items-center gap-2 mb-2 text-primary">
                  <SparklesIcon className="w-4 h-4" />
                  <span className="text-xs font-semibold uppercase tracking-wider">Protocol: {msg.intent || 'SYSTEM'}</span>
                </div>
              )}
              
              {msg.text && (
                <div className="whitespace-pre-wrap leading-relaxed">
                  {msg.text}
                </div>
              )}
              
              {msg.actions && msg.actions.length > 0 && (
                <div className="mt-4 pt-3 border-t border-outline-variant">
                  <p className="text-xs text-on-surface-variant mb-2 uppercase tracking-wide">Execution Log</p>
                  <ul className="space-y-1">
                    {msg.actions.map((act, i) => (
                      <li key={i} className="text-xs text-on-surface flex items-start gap-2">
                        <span className="text-green-500 mt-0.5">❯</span> {act}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              
              {msg.pdf && (
                <div className="mt-4 flex flex-col gap-2">
                  <a href={msg.pdf} target="_blank" rel="noreferrer" className="flex items-center gap-3 bg-primary-container/50 hover:bg-primary-container border border-primary/30 text-primary p-4 rounded-xl transition-all shadow-sm">
                    <DocumentTextIcon className="w-8 h-8" />
                    <div>
                      <div className="font-bold">Final Government Resolution</div>
                      <div className="text-xs opacity-80">Click to view/download PDF</div>
                    </div>
                  </a>
                  
                  {msg.context && msg.context.last_draft && (
                    <button 
                      onClick={() => {
                        setDraftState({
                          ...draftState,
                          finalResult: {
                            gr_id: msg.context.gr_id || null,
                            pdf_url: msg.pdf.replace("http://localhost:8080", "").replace(`http://${window.location.hostname}:8080`, ""),
                            docx_url: msg.pdf.replace("http://localhost:8080", "").replace(`http://${window.location.hostname}:8080`, "").replace(".pdf", ".docx"),
                            json_data: {
                              template_fields: msg.context.last_draft.template_fields,
                              conflicts: [],
                              references: msg.context.last_draft.references || []
                            }
                          }
                        });
                        navigate('/result');
                      }}
                      className="flex items-center justify-center gap-2 bg-amber-100 hover:bg-amber-200 border border-amber-300 text-amber-800 p-3 rounded-xl transition-all shadow-sm w-full font-bold text-sm"
                    >
                      <span className="material-symbols-outlined text-[18px]">edit_document</span>
                      Open in Full Editor
                    </button>
                  )}
                </div>
              )}
              
              {msg.missing_fields && msg.missing_fields.length > 0 && idx === messages.length - 1 && (
                <div className="mt-4 pt-4 border-t border-outline-variant">
                   <p className="text-xs text-on-surface-variant mb-3 uppercase tracking-wide font-semibold">Select Missing Information</p>
                   <div className="flex flex-col gap-3">
                      {msg.missing_fields.includes("department") && (
                          <select 
                            onChange={(e) => { if(e.target.value) setPrompt(prev => prev ? prev + ", " + e.target.value : e.target.value); }}
                            className="bg-surface-container border border-outline-variant text-on-surface text-sm rounded-lg focus:ring-primary focus:border-primary block w-full p-2.5"
                            defaultValue=""
                          >
                            <option value="" disabled>Select Department...</option>
                            <option value="Agriculture Department">Agriculture Department</option>
                            <option value="Finance Department">Finance Department</option>
                            <option value="Public Health Department">Public Health Department</option>
                            <option value="Rural Development Department">Rural Development Department</option>
                            <option value="Urban Development Department">Urban Development Department</option>
                          </select>
                      )}
                      
                      {msg.missing_fields.includes("policy_type") && (
                          <select 
                            onChange={(e) => { if(e.target.value) setPrompt(prev => prev ? prev + ", " + e.target.value : e.target.value); }}
                            className="bg-surface-container border border-outline-variant text-on-surface text-sm rounded-lg focus:ring-primary focus:border-primary block w-full p-2.5"
                            defaultValue=""
                          >
                            <option value="" disabled>Select Policy Type...</option>
                            <option value="Subsidy / Grant">Subsidy / Grant</option>
                            <option value="Administrative Order">Administrative Order</option>
                            <option value="Financial Allocation">Financial Allocation</option>
                            <option value="New Scheme Launch">New Scheme Launch</option>
                          </select>
                      )}
                   </div>
                </div>
              )}
              
              {msg.conflict_options && msg.conflict_options.length > 0 && idx === messages.length - 1 && (
                <div className="mt-4 pt-4 border-t border-outline-variant">
                   <p className="text-xs text-on-surface-variant mb-3 uppercase tracking-wide font-semibold text-error">Resolve Conflict</p>
                   <div className="flex flex-wrap gap-2">
                      {msg.conflict_options.map((opt, i) => (
                         <button 
                            key={i} 
                            onClick={() => { setPrompt(opt.value); }}
                            className="text-xs font-medium px-4 py-2 bg-error/10 hover:bg-error/20 text-error border border-error/20 hover:border-error/50 rounded-full transition-all shadow-sm"
                         >
                            {opt.label}
                         </button>
                      ))}
                      <button 
                          onClick={() => { setPrompt("I want custom changes: "); }}
                          className="text-xs font-medium px-4 py-2 bg-primary/10 hover:bg-primary/20 text-primary border border-primary/20 rounded-full transition-all shadow-sm"
                      >
                          Custom Changes
                      </button>
                   </div>
                </div>
              )}
              
              {msg.error && (
                <div className="text-error mt-2 text-sm">{msg.text}</div>
              )}
            </div>
          </div>
        ))}
        
        {isLoading && (
          <div className="flex justify-start w-full">
            <div className="bg-gradient-to-br from-surface-container-high/80 to-surface-container-low/50 border border-outline-variant rounded-2xl rounded-bl-none p-5 w-64 backdrop-blur-md shadow-lg">
              <div className="flex flex-col items-center justify-center gap-3">
                <div className="relative">
                    <ArrowPathIcon className="w-8 h-8 text-primary animate-spin" />
                    <div className="absolute inset-0 border-2 border-primary border-dashed rounded-full animate-[spin_3s_linear_reverse] opacity-30 scale-125"></div>
                </div>
                <div className="flex flex-col items-center mt-2">
                    <span className="text-primary font-bold text-sm tracking-wide">
                        Scanning {Math.min(loadingCount, totalGRs).toLocaleString('en-IN')} / {totalGRs.toLocaleString('en-IN')} GRs
                    </span>
                    <span className="text-on-surface-variant text-[10px] mt-1 text-center opacity-80 uppercase tracking-wider animate-pulse">
                        Analyzing Conflicts & Drafting...
                    </span>
                </div>
                
                {/* Progress bar */}
                <div className="w-full bg-surface-container-highest rounded-full h-1.5 mt-2 overflow-hidden shadow-inner">
                    <div 
                        className="bg-primary h-1.5 rounded-full transition-all duration-75 ease-linear shadow-[0_0_8px_rgba(59,130,246,0.8)]"
                        style={{ width: `${(Math.min(loadingCount, totalGRs) / totalGRs) * 100}%` }}
                    ></div>
                </div>
              </div>
            </div>
          </div>
        )}
        <div ref={endOfMessagesRef} />
      </div>
      
      {/* Input Area */}
      <div className="p-4 bg-surface-container-lowest/50 border-t border-outline-variant backdrop-blur-md">
        
        {/* Uploaded File Indicator */}
        {uploadedFile && (
            <div className="mb-3 flex items-center gap-2 text-xs text-primary bg-primary-container/50 border border-primary/20 rounded-full px-3 py-1.5 w-fit">
                {isUploading ? <ArrowPathIcon className="w-3 h-3 animate-spin" /> : <DocumentTextIcon className="w-3 h-3" />}
                {isUploading ? `Extracting ${uploadedFile.name}...` : `Attached: ${uploadedFile.name}`}
                {!isUploading && (
                    <button onClick={() => { setUploadedFile(null); setJarvisContext(prev => ({...prev, uploaded_document_text: null})); }} className="ml-2 hover:text-red-400">
                        <SpeakerXMarkIcon className="w-3 h-3" />
                    </button>
                )}
            </div>
        )}
        
        {/* Drag Overlay Hint */}
        {isDragging && (
            <div className="absolute inset-0 bg-primary/10 backdrop-blur-sm z-50 flex items-center justify-center rounded-xl pointer-events-none">
                <div className="bg-surface-container-highest p-6 rounded-2xl shadow-2xl border-2 border-primary border-dashed flex flex-col items-center gap-4">
                    <DocumentTextIcon className="w-12 h-12 text-primary animate-bounce" />
                    <p className="font-bold text-xl text-primary tracking-wider">DROP FILE TO ANALYZE</p>
                </div>
            </div>
        )}

        {/* Sticky Action Buttons */}
        {jarvisContext.status === "DRAFT_COMPLETED" && (
            <div className="px-6 pb-2 pt-2 flex gap-3 border-t border-outline-variant bg-surface-container-lowest/50 backdrop-blur-md">
                <button 
                    onClick={() => handleSend(null, "VALIDATE_CONSTITUTION")}
                    disabled={isLoading || isUploading}
                    className="flex-1 text-xs font-bold uppercase tracking-wider px-4 py-3 bg-amber-500/10 hover:bg-amber-500/20 text-amber-500 border border-amber-500/30 rounded-xl transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                    <span className="material-symbols-outlined text-[16px]">gavel</span> 
                    Check Validity
                </button>
                <button 
                    onClick={() => { 
                        handleSend(null, "FORWARD_TO_DEPUTY");
                        setTimeout(() => { window.location.href = "/queue"; }, 2000);
                    }}
                    disabled={isLoading || isUploading}
                    className="flex-1 text-xs font-bold uppercase tracking-wider px-4 py-3 bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 border border-blue-500/30 rounded-xl transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                    <span className="material-symbols-outlined text-[16px]">send</span> 
                    Forward
                </button>
            </div>
        )}

        <form onSubmit={handleSend} className="relative flex items-center">
          <input 
            type="file"
            ref={fileInputRef}
            onChange={(e) => handleFileUpload(e.target.files[0])}
            className="hidden"
            accept="application/pdf"
          />
          <button 
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isLoading || isUploading}
              className="absolute left-2 p-2 text-on-surface-variant hover:text-primary transition-colors disabled:opacity-50 z-10"
              title="Attach Document"
          >
              <PaperClipIcon className="w-5 h-5" />
          </button>
          
          <input 
            type="text"
            className="w-full bg-surface-container-high/50 border border-outline-variant text-on-surface rounded-full py-4 pl-12 pr-24 focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all placeholder-on-surface-variant/50 shadow-inner"
            placeholder="E.g., Generate a GR of 100 crore, or drop a PDF..."
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            disabled={isLoading || isUploading}
          />
          <div className="absolute right-2 flex items-center gap-1">
            <button 
              type="button"
              onClick={toggleListen}
              disabled={isLoading || isUploading}
              className={`p-2 rounded-full transition-all ${isListening ? 'bg-red-500/80 text-white animate-pulse shadow-[0_0_15px_rgba(239,68,68,0.6)]' : 'text-on-surface-variant hover:text-primary hover:bg-surface-container-highest'}`}
              title="Speak"
            >
              <MicrophoneIcon className="w-5 h-5" />
            </button>
            <button 
              id="jarvis-send-btn"
              type="submit"
              disabled={!prompt.trim() || isLoading || isUploading}
              className="p-2 bg-primary text-on-primary rounded-full hover:brightness-110 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-md"
            >
              <PaperAirplaneIcon className="w-5 h-5" />
            </button>
          </div>
        </form>
      </div>
      
    </div>
  );
}
