#!/bin/sh
# Installs outloud into ~/.outloud and puts the command in ~/.local/bin. Run it again any time, it only fetches what is missing.
# Remove everything: rm -rf ~/.outloud ~/.local/bin/outloud
set -eu
HOME_DIR="${OUTLOUD_HOME:-$HOME/.outloud}"
BIN_DIR="${OUTLOUD_BIN:-$HOME/.local/bin}"
HERE="$(cd "$(dirname "$0")" && pwd)"
# One fixed revision of https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX (Apache 2.0), each file checked by its SHA-256.
FROM="https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/1939ad2a8e416c0acfeecc08a694d14ef25f2231"

say() { printf '%s\n' "$*"; }
die() { say "outloud: $*" >&2; exit 1; }
sha() { if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1; }

command -v curl >/dev/null || die "curl is missing"
command -v espeak-ng >/dev/null || die "espeak-ng is missing. Mac: brew install espeak-ng   Debian/Ubuntu: sudo apt install espeak-ng"
PY=""
for p in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 13))'; then PY="$p"; break; fi
done
[ -n "$PY" ] || die "Python 3.10 to 3.13 is needed"

get() {  # get <path in the model repo> <file here> <sha256>
  if [ -f "$HOME_DIR/$2" ] && [ "$(sha "$HOME_DIR/$2")" = "$3" ]; then return; fi
  say "getting $2"
  curl -fL --progress-bar "$FROM/$1" -o "$HOME_DIR/$2.part"
  [ "$(sha "$HOME_DIR/$2.part")" = "$3" ] || { rm -f "$HOME_DIR/$2.part"; die "$2 did not arrive intact, try again"; }
  mv "$HOME_DIR/$2.part" "$HOME_DIR/$2"
}

mkdir -p "$HOME_DIR/voices" "$BIN_DIR"
get tokenizer.json            tokenizer.json        77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34
get onnx/model_quantized.onnx model.onnx            fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478
get voices/bm_george.bin      voices/bm_george.bin  c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc
get voices/bm_fable.bin       voices/bm_fable.bin   f889083196807b4adb15e9204252165f503b8d33d3982e681c52443c49d798f1
get voices/bf_emma.bin        voices/bf_emma.bin    669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73
get voices/af_heart.bin       voices/af_heart.bin   d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b
get voices/am_puck.bin        voices/am_puck.bin    fcf73c989033e9233e0b98713eca600c8c74dcc1614b37009d5450ff4a2274a0
get voices/am_michael.bin     voices/am_michael.bin 1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1

[ -x "$HOME_DIR/venv/bin/python" ] || "$PY" -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/python" -m pip install --quiet --disable-pip-version-check numpy onnxruntime
cp "$HERE/outloud.py" "$HOME_DIR/outloud.py"
printf '#!/bin/sh\nOUTLOUD_HOME="${OUTLOUD_HOME:-%s}" exec "%s/venv/bin/python" "%s/outloud.py" "$@"\n' "$HOME_DIR" "$HOME_DIR" "$HOME_DIR" > "$BIN_DIR/outloud"
chmod +x "$BIN_DIR/outloud"

say "done. Try: outloud \"hello, I live in your terminal now\""
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) say "note: $BIN_DIR is not on your PATH, so add it or call $BIN_DIR/outloud" ;; esac
