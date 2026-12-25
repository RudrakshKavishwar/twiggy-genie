"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Volume2, VolumeX } from "lucide-react";

type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number;
  onresult: ((event: { resultIndex: number; results: ArrayLike<
    ArrayLike<{ transcript: string; confidence: number }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null; onend: (() => void) | null;
  start: () => void; stop: () => void; abort: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition;
};

export default function VoiceControls({ input, setInput, busy, reply, replyIndex }: {
  input: string; setInput: (value: string) => void; busy: boolean; reply: string; replyIndex: number;
}) {
  const [supported, setSupported] = useState<boolean | null>(null);
  const [speech, setSpeech] = useState(false);
  const [listening, setListening] = useState(false);
  const [language, setLanguage] = useState("en-IN");
  const [notice, setNotice] = useState("");
  const [interim, setInterim] = useState("");
  const recognition = useRef<Recognition | null>(null);
  const lastReply = useRef(replyIndex);
  const inputRef = useRef(input);
  inputRef.current = input;
  useEffect(() => {
    const win = window as SpeechWindow;
    setSupported(Boolean(win.SpeechRecognition || win.webkitSpeechRecognition));
    setSpeech(localStorage.getItem("twiggy_speech") === "on");
    const savedLanguage = localStorage.getItem("twiggy_voice_language");
    if (savedLanguage === "en-IN" || savedLanguage === "hi-IN") setLanguage(savedLanguage);
    return () => { recognition.current?.abort(); window.speechSynthesis?.cancel(); };
  }, []);
  useEffect(() => {
    if (busy && recognition.current) {
      recognition.current.onresult = null;
      recognition.current.abort();
      recognition.current = null;
      setListening(false);
      setInterim("");
    }
  }, [busy]);
  useEffect(() => {
    if (replyIndex === lastReply.current) return;
    if (busy) return;
    lastReply.current = replyIndex;
    if (!speech || !reply || !window.speechSynthesis) return;
    const short = reply.trim();
    const safeReply = /^(?:Here are safe options|Your cart is |Confirm this order\?|This order exceeds Rs\. 2000|Order placed!|Aapka cart|Ye safe options|Kya ye order|Order Rs\. 2000|Order place ho gaya)/i;
    if (short.length > 240 || !safeReply.test(short) || /error|unavailable|couldn.t|failed|trace|https?:|[{}]/i.test(short)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(short);
    utterance.lang = language;
    window.speechSynthesis.speak(utterance);
  }, [reply, replyIndex, busy, speech, language]);
  function listen() {
    if (listening) { recognition.current?.stop(); return; }
    const win = window as SpeechWindow;
    const Constructor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Constructor) return;
    const instance = new Constructor();
    instance.lang = language;
    instance.interimResults = true;
    instance.continuous = true;
    instance.maxAlternatives = 3;
    const initialText = inputRef.current.trim();
    const finalParts = new Map<number, string>();
    window.speechSynthesis?.cancel();
    instance.onresult = event => {
      const partials: string[] = [];
      let lowConfidence = false;
      for (let index = 0; index < event.results.length; index++) {
        const result = event.results[index];
        const best = result[0];
        if (!best) continue;
        if (result.isFinal) {
          finalParts.set(index, best.transcript.trim());
          if (best.confidence > 0 && best.confidence < 0.65) lowConfidence = true;
        } else partials.push(best.transcript);
      }
      const transcript = [...finalParts.entries()].sort(([a], [b]) => a - b)
        .map(([, value]) => value).filter(Boolean).join(" ");
      if (transcript) setInput([initialText, transcript].filter(Boolean).join(" "));
      setInterim(partials.join(" ").trim());
      setNotice(lowConfidence ? "Some words may need correction. Review before sending." : "Listening…");
    };
    instance.onerror = event => {
      const messages: Record<string, string> = {
        "not-allowed": "Allow microphone access in your browser settings.",
        "audio-capture": "No microphone found. Check your input device.",
        "no-speech": "No speech detected. Try speaking closer to the microphone.",
        "network": "Speech recognition could not connect. Try again.",
        "aborted": "Voice input stopped.",
      };
      setNotice(messages[event.error] || "Voice input stopped. Please try again.");
      setListening(false);
    };
    instance.onend = () => {
      if (recognition.current !== instance) return;
      recognition.current = null;
      setListening(false);
      setInterim("");
      if (finalParts.size) setNotice("Review the transcript before sending.");
    };
    recognition.current = instance;
    try { instance.start(); setListening(true); setNotice("Listening…"); }
    catch { setNotice("Microphone unavailable."); setListening(false); }
  }
  function toggleSpeech() {
    const next = !speech;
    setSpeech(next);
    localStorage.setItem("twiggy_speech", next ? "on" : "off");
    if (!next) window.speechSynthesis?.cancel();
  }
  if (supported === null) return null;
  if (!supported) return <small className="voice-note">Voice input is unavailable in this browser.</small>;
  return <div className="voice-controls">
    <button type="button" className="voice-button" aria-label={listening ? "Stop listening" : "Start voice input"}
      disabled={busy} onClick={listen}>{listening ? <MicOff size={17}/> : <Mic size={17}/>}</button>
    <select aria-label="Speech language" value={language} disabled={listening} onChange={e => {
      setLanguage(e.target.value);
      localStorage.setItem("twiggy_voice_language", e.target.value);
    }}>
      <option value="en-IN">English</option><option value="hi-IN">Hindi</option>
    </select>
    {typeof window !== "undefined" && "speechSynthesis" in window && <button type="button" className="voice-button"
      aria-label={speech ? "Mute spoken replies" : "Enable spoken replies"} aria-pressed={speech}
      onClick={toggleSpeech}>{speech ? <Volume2 size={17}/> : <VolumeX size={17}/>}</button>}
    {notice && <small className="voice-note" role="status">{notice}</small>}
    {listening && interim && <small className="voice-note" aria-live="off">{interim}</small>}
  </div>;
}
