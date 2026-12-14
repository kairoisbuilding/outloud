#!/usr/bin/env python3
"""outloud: give your terminal a voice. Free, offline, no account.

  outloud "the build is green"         say it
  git log -1 --format=%s | outloud     say what comes in
  outloud --save note.wav "text"       write a file, stay silent
  outloud --voice am_puck "text"       use another voice once
  outloud --set-voice am_puck          use another voice from now on
  outloud --voices                     list the voices you have
  outloud --stop                       stop talking now
  outloud --mute | --unmute            silence everything, or bring it back
  outloud --hook                       read a Claude Code Stop event and say the start of the reply
"""
import argparse, fcntl, json, os, queue, re, shutil, signal, subprocess, sys, tempfile, threading, wave

HOME = os.environ.get("OUTLOUD_HOME") or os.path.expanduser("~/.outloud")
RATE = 24000        # Kokoro always speaks at 24 kHz
MAX_TOKENS = 500    # the model takes 510 at most, with a pad on each side

# ---------------------------------------------------------------- text

def clean(text):
    """Turn Markdown into something worth hearing: no code, tables, links or symbols."""
    text = re.sub(r"```.*?(```|\Z)", "\n", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)                    # images
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)                # links keep their words
    text = re.sub(r"https?://\S+", "", text)
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("|") or re.fullmatch(r"[-*_=\s]{3,}", line):
            continue
        line = re.sub(r"^(#{1,6}|>|[-*+]|\d+[.)])\s+", "", line)
        line = re.sub(r"\*\*|__|`|(?<!\w)[*_]|[*_](?!\w)", "", line)
        line = re.sub(r"[←-⇿⌀-➿⬀-⯿️\U0001f000-\U0001faff]", "", line).strip()
        if line:
            lines.append(line if line[-1] in ".!?:;…" else line + ".")  # a bullet is a sentence when spoken
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?…])\s+", text) if re.search(r"\w", s)]


def halves(s):
    """Cut a sentence that is too long for the model, at the comma or space nearest its middle."""
    mid = len(s) // 2
    cuts = [m.end() for m in re.finditer(r"[,;:]\s", s)] or [m.end() for m in re.finditer(r"\s", s)]
    cuts = [c for c in cuts if 0 < c < len(s)]
    at = min(cuts, key=lambda c: abs(c - mid)) if cuts else mid
    return s[:at].strip(), s[at:].strip()

# ---------------------------------------------------------------- sound

# espeak-ng writes standard phonetics, Kokoro was trained on its own set. This maps one to the other.
# The table follows misaki (Apache 2.0), the text front end made for Kokoro.
BOTH = [("ʔˌn̩", "tn"), ("ʔn", "tn"), ("ʔ", "t"), ("a^ɪ", "I"), ("a^ʊ", "W"), ("d^ʒ", "ʤ"), ("e^ɪ", "A"), ("t^ʃ", "ʧ"),
        ("ɔ^ɪ", "Y"), ("ə^l", "ᵊl"), ("ʲ", ""), ("ɚ", "əɹ"), ("r", "ɹ"), ("x", "k"), ("ç", "k"), ("ɐ", "ə"), ("ɬ", "l"), ("̃", "")]
US = [("o^ʊ", "O"), ("ɜːɹ", "ɜɹ"), ("ɜː", "ɜɹ"), ("ɪə", "iə"), ("ː", ""), ("ɾ", "T")]
UK = [("e^ə", "ɛː"), ("iə", "ɪə"), ("ə^ʊ", "Q"), ("o^ʊ", "Q")]
# espeak glues small words together, and Kokoro then swallows one of them.
UNGLUE = [("wʌzə ", "wʌz ə "), ("ɪnðə", "ɪn ðə"), ("hædtə", "hæd tə"), ("əɹɹ", "əɹ"), ("təbi", "tə bi"), ("wʌzðə", "wʌz ðə"), ("wɒzðə", "wɒz ðə")]


def phonemes(text, british):
    out = ""
    for part in re.findall(r"[^.,?!;:…]+|[.,?!;:…]+", text.replace("...", "…")):
        if part[0] in ".,?!;:…":
            out = out.rstrip() + part + " "
        elif part.strip():
            p = subprocess.run(["espeak-ng", "-q", "--ipa=3", "--tie=^", "-v", "en-gb" if british else "en-us", "--", part.strip()],
                               capture_output=True, text=True, check=True).stdout
            p = " ".join(p.split())
            for a, b in BOTH + (UK if british else US):
                p = p.replace(a, b)
            p = p.replace("^", "")
            for a, b in UNGLUE:
                p = p.replace(a, b)
            out += p
    return out.strip()


class Voice:
    def __init__(self, name, speed):
        import numpy, onnxruntime
        self.np, self.name, self.speed = numpy, name, speed
        path = os.path.join(HOME, "voices", name + ".bin")
        if not os.path.exists(path):
            sys.exit(f"outloud: no voice called {name}. Try: outloud --voices")
        with open(os.path.join(HOME, "tokenizer.json"), encoding="utf-8") as f:
            self.vocab = json.load(f)["model"]["vocab"]
        self.style = numpy.fromfile(path, numpy.float32).reshape(-1, 1, 256)
        self.net = onnxruntime.InferenceSession(os.path.join(HOME, "model.onnx"), providers=["CPUExecutionProvider"])

    def say(self, sentence):
        """One sentence in, 16-bit sound out."""
        np = self.np
        ids = [self.vocab[c] for c in phonemes(sentence, self.name[0] == "b") if c in self.vocab]
        if not ids:
            return b""
        if len(ids) > MAX_TOKENS:
            a, b = halves(sentence)
            return self.say(a) + self.say(b) if a and b else b""
        x = self.net.run(None, {"input_ids": np.array([[0, *ids, 0]], np.int64), "style": self.style[len(ids)],
                                "speed": np.array([self.speed], np.float32)})[0].ravel()
        return (np.clip(np.nan_to_num(x), -1, 1) * 32767).astype("<i2").tobytes()


def write_wav(path, sound):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(sound)


def player():
    for cmd in (["afplay"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(cmd[0]):
            return cmd
    sys.exit("outloud: no audio player found (afplay, paplay, aplay or ffplay)")


def speak(text, voice):
    """Play each sentence while the next one is being made, so the first word comes early."""
    play, ready, tmp = player(), queue.Queue(), tempfile.mkdtemp(prefix="outloud-")

    def make():
        try:
            for i, s in enumerate(sentences(text)):
                path = os.path.join(tmp, f"{i}.wav")
                write_wav(path, voice.say(s)); ready.put(path)
        finally:
            ready.put(None)

    playing = []

    def quit(*_):                                                       # outloud --stop: end the sound too, not only this
        for p in playing:
            p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, quit)
    pidfile = os.path.join(HOME, "pid")
    with open(os.path.join(HOME, "lock"), "w") as lock:
        threading.Thread(target=make, daemon=True).start()
        fcntl.flock(lock, fcntl.LOCK_EX)                                # two messages never talk over each other
        try:
            with open(pidfile, "w") as f:
                f.write(str(os.getpid()))
            while (path := ready.get()):
                playing[:] = [subprocess.Popen([*play, path])]
                playing[0].wait()
        finally:
            if os.path.exists(pidfile):
                os.remove(pidfile)
            shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- commands

def stop():
    try:
        with open(os.path.join(HOME, "pid")) as f:
            os.kill(int(f.read()), signal.SIGTERM)
    except (OSError, ValueError):
        print("nothing is playing")


def hook():
    """Called by Claude Code when a reply is finished. Hands the start of it to a speaker and gets out of the way."""
    try:
        reply = json.load(sys.stdin).get("last_assistant_message") or ""
    except (ValueError, AttributeError):
        return
    text = " ".join(sentences(clean(reply))[:int(os.environ.get("OUTLOUD_SENTENCES", "2"))])
    if text and not os.path.exists(os.path.join(HOME, "mute")):
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--", text], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    p = argparse.ArgumentParser(prog="outloud", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage="outloud [options] [text]")
    p.add_argument("text", nargs="*", help=argparse.SUPPRESS)
    p.add_argument("--save", metavar="FILE"); p.add_argument("--voice", metavar="NAME"); p.add_argument("--set-voice", metavar="NAME")
    p.add_argument("--speed", type=float, default=float(os.environ.get("OUTLOUD_SPEED", "1.05")))
    for flag in ("voices", "stop", "mute", "unmute", "hook"):
        p.add_argument("--" + flag, action="store_true")
    a = p.parse_args()
    mute, chosen = os.path.join(HOME, "mute"), os.path.join(HOME, "voice")
    have = sorted(f[:-4] for f in os.listdir(os.path.join(HOME, "voices")) if f.endswith(".bin")) if os.path.isdir(os.path.join(HOME, "voices")) else []
    if a.hook: return hook()
    if a.stop: return stop()
    if a.mute: open(mute, "w").close(); return print("muted")
    if a.unmute:
        if os.path.exists(mute): os.remove(mute)
        return print("unmuted")
    if a.voices: return print("\n".join(have) or "no voices yet, run install.sh")
    if a.set_voice:
        if a.set_voice not in have: sys.exit(f"outloud: no voice called {a.set_voice}. Try: outloud --voices")
        with open(chosen, "w") as f: f.write(a.set_voice)
        return print("voice:", a.set_voice)
    text = clean(" ".join(a.text) if a.text else ("" if sys.stdin.isatty() else sys.stdin.read()))
    if not text: return p.print_help()
    if os.path.exists(mute) and not a.save: return print("muted")
    if not have: sys.exit("outloud: not installed yet, run install.sh")
    name = a.voice or (open(chosen).read().strip() if os.path.exists(chosen) else "bm_george")
    voice = Voice(name, a.speed)
    if a.save:
        write_wav(a.save, b"".join(voice.say(s) for s in sentences(text))); return print("saved", a.save)
    speak(text, voice)


if __name__ == "__main__":
    main()
