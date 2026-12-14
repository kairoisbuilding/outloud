# outloud

Give your terminal a voice. It can also read Claude Code's replies to you, so you can look away from the screen while it works.

Free, offline after the install, no account, no API key. One Python file.

```sh
outloud "the build is green"
git log -1 --format=%s | outloud
make test && outloud "tests pass" || outloud "something broke"
```

This is what it sounds like (turn the sound on):

https://github.com/user-attachments/assets/b02021f4-6792-4e03-ad79-19742ed5996e

## Install

You need `espeak-ng` and Python 3.10 to 3.13.

```sh
brew install espeak-ng        # Debian or Ubuntu: sudo apt install espeak-ng
git clone https://github.com/kairoisbuilding/outloud
cd outloud && sh install.sh
```

The installer downloads the voice model (92 MB) and six voices into `~/.outloud`, checks every file against a fixed SHA-256, and puts the `outloud` command in `~/.local/bin`. After that nothing leaves your computer.

I use it on a Mac with Apple silicon. It should work on Linux too (it looks for `paplay`, `aplay` or `ffplay`), but I haven't tested that yet. If you try it, open an issue and tell me how it went.

## Let Claude Code talk

Add this to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [{ "type": "command", "command": "~/.local/bin/outloud --hook" }] }
    ]
  }
}
```

When Claude finishes a reply, you hear the first two sentences. Code blocks, tables and links are skipped, because nobody wants to hear a table. The hook hands the text over and returns right away, so it never slows Claude down.

Want more than two? Set `OUTLOUD_SENTENCES=5`.

## Everything else

| Command | What it does |
|---|---|
| `outloud --save note.wav "text"` | writes a file and stays silent |
| `outloud --voices` | lists the voices |
| `outloud --set-voice am_puck` | changes the voice from now on |
| `outloud --speed 1.2 "text"` | talks faster |
| `outloud --stop` | stops talking now |
| `outloud --mute`, `outloud --unmute` | silences everything, or brings it back |

Voices that start with `a` are American and `b` are British. The second letter is `f` for female and `m` for male. Two messages at once wait for each other instead of talking over each other.

## How it works

`espeak-ng` turns the text into phonetics, a small table maps those to the sounds [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) was trained on, and Kokoro makes the audio on your CPU. Each sentence plays while the next one is being made, so you don't wait for the whole text.

Tests: `python3 -m unittest`

## Credits

- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) by hexgrad, Apache 2.0, in the [ONNX version](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX) by onnx-community
- [misaki](https://github.com/hexgrad/misaki), Apache 2.0, for the phonetics table
- [espeak-ng](https://github.com/espeak-ng/espeak-ng), GPL 3.0, installed separately

outloud itself is [MIT](LICENSE).
