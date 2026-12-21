"""
text_to_speech.py
Task 9: text to speech for AGNI (Student 2), using Windows' built-in voices.
Offline. Windows only. No packages needed.

    from text_to_speech import SpeechOutput
    SpeechOutput().speak("Hello", language="en")   # also "hi", "hinglish"
"""

import os
import subprocess
import sys

# "hinglish" is Hindi written in Latin letters, so an English voice reads it.
_LANG_TO_CULTURE = {"en": "en", "hi": "hi", "hinglish": "en"}

_SPEAK_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$lang = $env:AGNI_TTS_LANG
$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like "$lang*" } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name); Write-Output ("VOICE:" + $v.VoiceInfo.Name) } else { Write-Output "VOICE:NONE" }
$s.Rate = [int]$env:AGNI_TTS_RATE
$s.Speak($env:AGNI_TTS_TEXT)
"""

_LIST_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name + " | " + $_.VoiceInfo.Culture.Name + " | enabled=" + $_.Enabled }
"""


def _run_ps(script, env_extra=None, timeout=60, on_start=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace")
    if on_start:
        on_start(proc)          # lets SpeechOutput.stop() reach the running process
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    return subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)


class SpeechOutput:
    def __init__(self):
        self._proc = None       # the PowerShell process that is speaking right now
        self._stopped = False

    def stop(self):
        """Cuts off the sentence being spoken right now. Safe to call from another
        thread, and safe if nothing is being spoken. speak() then returns quickly
        with {"ok": False, "stopped": True, "error": "stopped"}."""
        self._stopped = True
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    def list_voices(self):
        """Returns the installed voices as text lines."""
        if sys.platform != "win32":
            return ["Only Windows is supported."]
        r = _run_ps(_LIST_PS)
        return [l.strip() for l in r.stdout.splitlines() if l.strip()]

    def speak(self, text, language="en", rate=0):
        """
        Speaks `text` and waits until it finishes.
        language: "en", "hi" or "hinglish". rate: -10 (slow) .. 10 (fast).
        Returns {"ok", "voice", "voice_found", "error"}. Never raises.
        stop() from another thread ends it early ("stopped": True in the result).
        If no voice exists for the language, the default voice is used and
        voice_found is False (Hindi text then will NOT be read correctly).
        """
        out = {"ok": False, "voice": None, "voice_found": False, "error": None}
        self._stopped = False
        text = (text or "").strip()
        if not text:
            out["error"] = "No text to speak."
            return out
        if sys.platform != "win32":
            out["error"] = "Only Windows is supported."
            return out
        try:
            r = _run_ps(_SPEAK_PS, {
                "AGNI_TTS_TEXT": text,
                "AGNI_TTS_LANG": _LANG_TO_CULTURE.get(language, "en"),
                "AGNI_TTS_RATE": str(int(max(-10, min(10, rate)))),
            }, on_start=lambda p: setattr(self, "_proc", p))
            if self._stopped:
                out["error"] = "stopped"
                out["stopped"] = True
                return out
            for line in r.stdout.splitlines():
                if line.startswith("VOICE:"):
                    name = line[6:].strip()
                    out["voice"] = None if name == "NONE" else name
                    out["voice_found"] = out["voice"] is not None
            out["ok"] = r.returncode == 0
            if not out["ok"]:
                out["error"] = (r.stderr or "PowerShell failed").strip()[:300]
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return out


if __name__ == "__main__":
    tts = SpeechOutput()
    print("Installed voices:")
    for line in tts.list_voices():
        print("  ", line)
    print()
    print(tts.speak("There is a table ahead and a chair on your left.", "en"))
    print(tts.speak("आपके सामने एक मेज़ है और बाईं ओर एक कुर्सी है।", "hi"))
    print(tts.speak("Aapke saamne ek table hai aur left side mein ek chair hai.", "hinglish"))