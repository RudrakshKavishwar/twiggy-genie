"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Volume2, VolumeX } from "lucide-react";

type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null; onend: (() => void) | null;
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
  const recognition = useRef<Recognition | null>(null);
  const lastReply = useRef(replyIndex);
  const inputRef = useRef(input);
  inputRef.current = input;
  useEffect(() => {
    const win = window as SpeechWindow;
    setSupported(Boolean(win.SpeechRecognition || win.webkitSpeechRecognition));
    setSpeech(localStorage.getItem("twiggy_speech") === "on");
    return () => { recognition.current?.abort(); window.speechSynthesis?.cancel(); };
  }, []);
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
    instance.interimResults = false;
    instance.continuous = false;
    instance.onresult = event => {
      const transcript = Array.from(event.results, result => result[0].transcript).join(" ").trim();
      if (transcript) setInput([inputRef.current, transcript].filter(Boolean).join(" "));
      setNotice("Review the transcript before sending.");
    };
    instance.onerror = () => { setNotice("Microphone unavailable. Check browser permissions."); setListening(false); };
    instance.onend = () => setListening(false);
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
    <select aria-label="Speech language" value={language} onChange={e => setLanguage(e.target.value)}>
      <option value="en-IN">English</option><option value="hi-IN">Hindi</option>
    </select>
    {typeof window !== "undefined" && "speechSynthesis" in window && <button type="button" className="voice-button"
      aria-label={speech ? "Mute spoken replies" : "Enable spoken replies"} aria-pressed={speech}
      onClick={toggleSpeech}>{speech ? <Volume2 size={17}/> : <VolumeX size={17}/>}</button>}
    {notice && <small className="voice-note" role="status">{notice}</small>}
  </div>;
}
