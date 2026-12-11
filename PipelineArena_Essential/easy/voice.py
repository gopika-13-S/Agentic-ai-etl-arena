"""Microphone button for the Copilot text bar.

Uses the browser's built-in speech recognition (Web Speech API). Honest limits, shown to the person too:
* Works in Chrome, Edge and Safari. Firefox does not support it.
* Needs a secure page (https:// or localhost) and the person's permission to use the microphone.
* In Chrome and Edge the audio is processed by the browser vendor's online speech service.
If anything is missing, the button explains it in plain words and points to keyboard dictation instead.

The spoken words are typed INTO the text bar. The person reads them, can fix them, and presses Enter. Nothing runs by itself.
"""
import streamlit as st
import streamlit.components.v1 as components

MESSAGES = {
    "unsupported": "Voice typing isn't available in this browser. Try Chrome, Edge or Safari, or use your keyboard's built-in "
                   "dictation (Windows key + H on Windows, the microphone key on a phone keyboard).",
    "insecure": "Voice typing only works on a secure page (https:// or localhost). You can still type, or use your keyboard's dictation.",
    "denied": "The microphone is blocked. Click the lock icon next to the web address, allow the microphone, and try again. "
              "You can also type your request.",
    "no_mic": "I couldn't find a microphone. Please plug one in or check your sound settings, or type your request instead.",
    "no_speech": "I didn't hear anything. Press the microphone and try again, speaking close to it.",
    "network": "Voice typing needs an internet connection in this browser. Please check it, or type your request.",
    "busy": "The microphone is already being used by another app or tab. Close it and try again.",
    "other": "Voice typing didn't work this time. Please try again, or type your request.",
    "no_box": "I heard you, but couldn't type it into the box for you. Your words are shown here, so you can copy them:",
}

HTML = """
<style>
 body{margin:0;overflow:hidden;font-family:system-ui,sans-serif;color:#2a1a16}
 #row{display:flex;flex-direction:column-reverse;align-items:flex-end;gap:6px;position:fixed;right:0;bottom:0}
 #mic{width:36px;height:36px;box-sizing:border-box;flex:none;padding:0;display:grid;place-items:center;border:2px solid #d8a56e;border-radius:50%;background:#8c1a2d;color:#fff;cursor:pointer}
 #mic:hover{background:#a8243a} #mic.on{background:#FC1D95;color:#fff;animation:p 1s infinite}
 @keyframes p{50%{opacity:.6}} #msg{font-size:12px;line-height:1.3;background:#fff;border:1px solid #FC1D9577;border-radius:8px;padding:6px 8px;max-height:100px;overflow:auto} #msg:empty{display:none} #msg.err{color:#96650f}
 #copy{position:fixed;right:42px;bottom:4px;display:none;margin-top:4px;font-size:12px}
</style>
<div id="row"><button id="mic" title="Speak your request" aria-label="Speak your request"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><rect x="8.5" y="2" width="7" height="13" rx="3.5" fill="currentColor"/><path d="M5 11a7 7 0 0014 0M12 18v4" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg></button><span id="msg"></span></div>
<input id="copy" readonly>
<script>
const M = __MESSAGES__;
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const btn = document.getElementById('mic'), msg = document.getElementById('msg'), copy = document.getElementById('copy');
const size = (w, h) => { const f = window.frameElement; if (f) { f.style.width = w + 'px'; f.style.height = h + 'px'; f.style.maxWidth = 'none'; f.style.marginLeft = (36 - w) + 'px'; f.style.marginTop = (36 - h) + 'px'; } };
let timer = null;
const hush = () => { msg.textContent = ''; copy.style.display = 'none'; size(36, 36); };
const say = (t, err) => { clearTimeout(timer); size(250, 150); msg.textContent = t; msg.className = err ? 'err' : ''; timer = setTimeout(hush, err ? 12000 : 6000); };
msg.onclick = hush;
let rec = null, heard = '';
function fill(text) {
  try {
    const d = (window.frameElement && window.frameElement.closest('[class*="st-key-bar_"]')) || window.parent.document;
    const el = d.querySelector('textarea[data-testid="stChatInputTextArea"]') || d.querySelector('[data-testid="stChatInput"] textarea');
    if (!el) throw new Error('no box');
    const set = Object.getOwnPropertyDescriptor(window.parent.HTMLTextAreaElement.prototype, 'value').set;
    set.call(el, text);
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.focus();
    return true;
  } catch (e) { return false; }
}
btn.onclick = () => {
  if (rec) { rec.stop(); return; }
  if (!SR) return say(M.unsupported, true);
  if (!window.isSecureContext) return say(M.insecure, true);
  rec = new SR();
  rec.lang = navigator.language || 'en-US';
  rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
  heard = ''; copy.style.display = 'none';
  rec.onstart = () => { btn.classList.add('on'); say('Listening... speak now, then pause.'); };
  rec.onresult = (e) => {
    heard = Array.from(e.results).map(r => r[0].transcript).join(' ').trim();
    say('Heard: ' + heard);
  };
  rec.onerror = (e) => {
    const k = {'not-allowed': 'denied', 'service-not-allowed': 'denied', 'audio-capture': 'no_mic', 'no-speech': 'no_speech',
               'network': 'network'}[e.error] || 'other';
    say(M[k], true); heard = '';
  };
  rec.onend = () => {
    btn.classList.remove('on'); rec = null;
    if (!heard) return;
    if (fill(heard)) say('Typed into the box: "' + heard + '". Check it, then press Enter.');
    else { say(M.no_box, true); copy.value = heard; copy.style.display = 'block'; copy.select(); }
  };
  try { rec.start(); } catch (e) { say(M.busy, true); rec = null; }
};
size(36, 36);
if (!SR) btn.title = 'Voice typing is not available in this browser';
</script>
"""


def mic_html():
    import json
    return HTML.replace("__MESSAGES__", json.dumps(MESSAGES))


def mic_button(height=36):
    """Draw the microphone button (positioned inside the chat box by input_bar)."""
    if hasattr(st, "iframe"):                     # newer Streamlit: components.html is being retired
        st.iframe(mic_html(), height=height, width=36)
    else:
        components.html(mic_html(), height=height)


def input_bar(name, placeholder, **kwargs):
    """st.chat_input with the microphone inside its right side."""
    with st.container(key=f"bar_{name}"):
        st.chat_input(placeholder, **kwargs)
        if not kwargs.get("disabled"):
            with st.container(key=f"mic_{name}"):
                mic_button()
