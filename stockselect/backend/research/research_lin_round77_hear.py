"""Round 77, the listening step: what 強哥 says in his streams, as text, by speech recognition on this computer (sherpa-onnx, SenseVoice). Nothing is sent anywhere.
For every stream of research/lin_round49/streams.csv: download the sound only, recognise it in pieces of 20 seconds, keep the text, delete the sound.
Run:  python -X utf8 research_lin_round77_hear.py <folder of the recogniser> <folder for the text> [--workers 4] [--only VIDEO ...]"""
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import argparse
import csv
import ctypes
import json
import queue
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parents[1]
PIECE = 20
# the smallest sound in his own voice: newer streams also carry an English one made by a machine, and YouTube calls that the default
SOUND = "ba[format_note*=original][abr<60]/ba[language^=zh][abr<60]/ba[language!^=?en][abr<60]/ba[language!^=?en]/w[language!^=?en]"


def recogniser(folder):
    sys.path.insert(0, str(folder / "asrlib"))
    ctypes.WinDLL(str(folder / "asrlib" / "Scripts" / "onnxruntime.dll"))
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(folder / "model.int8.onnx"), tokens=str(folder / "tokens.txt"), num_threads=1, language="zh", use_itn=True)


def hear(case):
    folder, sound, out = case
    import numpy as np
    global REC
    if "REC" not in globals():
        REC = recogniser(folder)
    start, rows = time.time(), []
    pipe = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-threads", "1", "-i", str(sound), "-ar", "16000", "-ac", "1", "-f", "s16le", "-"], stdout=subprocess.PIPE)
    while piece := pipe.stdout.read(32000 * PIECE):
        s = REC.create_stream()
        s.accept_waveform(16000, np.frombuffer(piece[:len(piece) // 2 * 2], np.int16).astype(np.float32) / 32768)
        REC.decode_stream(s)
        rows.append([len(rows) * PIECE, s.result.text])
    pipe.wait()
    text = "".join(t for _, t in rows)
    if sum("一" <= c <= "鿿" for c in text) < .5 * len(text) or len(text) < 200:
        raise RuntimeError(f"not his voice, or no sound: {sound}")
    out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
    sound.unlink()
    return out.stem, len(rows) * PIECE, time.time() - start


def fetch(video, folder):
    """The sound only, in the smallest form there is."""
    subprocess.run([sys.executable, "-m", "yt_dlp", "-q", "--no-warnings", "--no-progress", "-f", SOUND, "-o", str(folder / "%(id)s.%(ext)s"), f"https://www.youtube.com/watch?v={video}"], check=True, timeout=900)
    return next(p for p in folder.iterdir() if p.stem == video and p.suffix not in (".part", ".ytdl"))


def run(tools, out, workers, only):
    out.mkdir(parents=True, exist_ok=True)
    sounds = out / "sound"
    sounds.mkdir(exist_ok=True)
    with open(HERE / "research" / "lin_round49" / "streams.csv", encoding="utf-8-sig", newline="") as f:
        videos = [r["video"] for r in sorted(csv.DictReader(f), key=lambda r: r["day"], reverse=True)]
    videos = [v for v in (only or videos) if not (out / f"{v}.json").exists()]
    ready, failed = queue.Queue(maxsize=workers * 2), []

    def downloads():
        for v in videos:
            for attempt in range(3):
                try:
                    ready.put((v, fetch(v, sounds)))
                    break
                except Exception as e:
                    time.sleep(20 * (attempt + 1))
                    if attempt == 2:
                        failed.append((v, repr(e)[:200]))
            time.sleep(1)
        ready.put(None)

    threading.Thread(target=downloads, daemon=True).start()
    print(len(videos), "streams to hear", flush=True)
    done, pending = 0, set()
    with ProcessPoolExecutor(workers) as pool:
        more = True
        while more or pending:
            while more and len(pending) < workers:
                item = ready.get()
                if item is None:
                    more = False
                else:
                    pending.add(pool.submit(hear, (tools, item[1], out / f"{item[0]}.json")))
            for f in [f for f in pending if f.done()]:
                pending.discard(f)
                done += 1
                try:
                    v, length, took = f.result()
                    print(f"{time.strftime('%H:%M:%S')} {done} {v} {length // 60} min heard in {took:.0f} s", flush=True)
                except Exception as e:
                    failed.append(("?", repr(e)[:200]))
            time.sleep(.5)
    print("failed", failed, flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("tools", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--only", nargs="*")
    a = a.parse_args()
    run(a.tools.resolve(), a.out.resolve(), a.workers, a.only)
