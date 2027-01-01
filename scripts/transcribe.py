#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#     "faster-whisper",
#     "nvidia-cublas-cu12; sys_platform == 'linux'",
#     "nvidia-cudnn-cu12==9.*; sys_platform == 'linux'",
# ]
# ///
"""Transcribes the Japanese speech in a video into short numbered cues.

Writes cues.json (timings and text) and cues.txt (a readable listing for the translator) to the work directory.
"""

import argparse
import ctypes
import glob
import json
import os
import site
import subprocess
import time

# CTranslate2 finds the pip-installed CUDA libraries only if they are already loaded.
for pattern in ("cublas/lib/libcublasLt.so*", "cublas/lib/libcublas.so*", "cudnn/lib/libcudnn*.so*"):
    for root in site.getsitepackages():
        for library in sorted(glob.glob(os.path.join(root, "nvidia", pattern))):
            ctypes.CDLL(library, mode=ctypes.RTLD_GLOBAL)

import ctranslate2
import numpy as np
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000
GO_TERMS = ("囲碁、黒、白、ハネ、ノビ、ツギ、キリ、オサエ、カカリ、シマリ、ツケ、コスミ、ケイマ、トビ、カタツキ、"
            "ノゾキ、モタレ、サバキ、シノギ、先手、後手、厚み、模様、コウ、シチョウ、定石、ヨセ、隅、辺、中央")
MAX_CUE_SECONDS = 6.0
MAX_CUE_CHARACTERS = 34
SPLIT_GAP_SECONDS = 0.8
MIN_CUE_SECONDS = 0.6
MAX_WORD_SECONDS = 2.0
NORMAL_WORD_SECONDS = 0.5
LOW_CONFIDENCE = 0.4
CONTINUATION_CHARACTERS = tuple("でにをはがのとりるっれろくきてたしまんなよねへやも")


def read_audio(path, start, duration):
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(start)]
    if duration:
        command += ["-t", str(duration)]
    # Undecodable audio is replaced with silence, because dropping it would shift every later cue.
    command += ["-i", path, "-vn", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SAMPLE_RATE),
                "-f", "s16le", "-"]
    raw = subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def tighten(words):
    """Shortens words that Whisper stretched across a silence, keeping the edge that touches speech."""
    result = []
    for index, word in enumerate(words):
        start, end = word["start"], word["end"]
        if end - start > MAX_WORD_SECONDS:
            touches_next = index + 1 < len(words) and words[index + 1]["start"] - end < 0.1
            if touches_next:
                start = end - NORMAL_WORD_SECONDS
            else:
                end = start + NORMAL_WORD_SECONDS
        result.append({**word, "start": start, "end": end})
    return result


def split(words):
    """Splits words into cues at pauses, then at the best break inside any cue that is still too long."""
    groups, current = [], []
    for word in words:
        if current and word["start"] - current[-1]["end"] > SPLIT_GAP_SECONDS:
            # A fragment of one or two characters before the pause is the beginning of the next phrase.
            fragment = len(current)
            while fragment and not current[fragment - 1]["text"].endswith(("、", "。")):
                fragment -= 1
            if sum(len(item["text"]) for item in current[fragment:]) > 2:
                fragment = len(current)
            if fragment:
                groups.append(current[:fragment])
            current = [{**item, "start": word["start"], "end": word["start"]} for item in current[fragment:]]
        current.append(word)
        if word["text"].endswith(("。", "？", "?", "！")):
            groups.append(current)
            current = []
    if current:
        groups.append(current)

    cues = []
    while groups:
        group = groups.pop(0)
        seconds = group[-1]["end"] - group[0]["start"]
        characters = sum(len(word["text"]) for word in group)
        if len(group) < 4 or (seconds <= MAX_CUE_SECONDS and characters <= MAX_CUE_CHARACTERS):
            cues.append(group)
            continue

        def score(index):
            text = group[index - 1]["text"]
            gap = group[index]["start"] - group[index - 1]["end"]
            boundary = 1.5 if text.endswith(("、", ",")) else 0.5 if text.endswith(("ね", "て", "ば", "ど", "で", "が", "は")) else 0
            if group[index]["text"].startswith(CONTINUATION_CHARACTERS):
                boundary -= 1
            middle = (group[index]["start"] - group[0]["start"]) / max(seconds, 0.1)
            return boundary + 2 * gap - 2 * abs(middle - 0.5)

        best = max(range(2, len(group) - 1), key=score)
        groups[:0] = [group[:best], group[best:]]
    return cues


def merge_short(cues):
    """Joins each cue that the next one would replace almost immediately to that next cue, and numbers the result."""
    result = []
    for cue in cues:
        if result and cue["start"] - result[-1]["start"] < MIN_CUE_SECONDS:
            previous = result.pop()
            cue = {**cue, "start": previous["start"], "ja": previous["ja"] + cue["ja"],
                   "unsure": previous["unsure"] + cue["unsure"]}
        result.append(cue)
    return [{"id": number, **cue} for number, cue in enumerate(result, 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("work_directory")
    parser.add_argument("--names", default="", help="Japanese names from the intro titles, separated by 、")
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto",
                        help="Where to run Whisper. The default uses an NVIDIA GPU if there is one.")
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--duration", type=float)
    args = parser.parse_args()

    os.makedirs(args.work_directory, exist_ok=True)
    audio = read_audio(args.video, args.start, args.duration)
    began = time.time()
    device = args.device
    if device == "auto":
        device = "cuda" if ctranslate2.get_cuda_device_count() else "cpu"
    print(f"Transcribing on {device}", flush=True)
    model = WhisperModel("large-v3", device=device, compute_type="float16" if device == "cuda" else "int8")
    # Decoding is sequential because the batched pipeline misses short announcements and splits phrases.
    segments, _ = model.transcribe(
        audio, language="ja", beam_size=5, vad_filter=True, word_timestamps=True,
        vad_parameters={"min_silence_duration_ms": 500}, condition_on_previous_text=False,
        hallucination_silence_threshold=2, hotwords="、".join(filter(None, [args.names, GO_TERMS])))

    cues = []
    for segment in segments:
        words = tighten([{"start": w.start, "end": w.end, "text": w.word.strip(), "probability": w.probability}
                         for w in segment.words or []])
        for group in split(words):
            unsure = [w["text"] for w in group if w["probability"] < LOW_CONFIDENCE]
            cues.append({"start": round(group[0]["start"] + args.start, 3),
                         "end": round(group[-1]["end"] + args.start, 3),
                         "ja": "".join(w["text"] for w in group), "unsure": unsure})
    cues = merge_short(cues)

    with open(os.path.join(args.work_directory, "cues.json"), "w", encoding="utf-8") as file:
        json.dump(cues, file, ensure_ascii=False, indent=1)
    with open(os.path.join(args.work_directory, "cues.txt"), "w", encoding="utf-8") as file:
        for cue in cues:
            minutes, seconds = divmod(int(cue["start"]), 60)
            unsure = f"  ?{'/'.join(cue['unsure'])}" if cue["unsure"] else ""
            file.write(f"{cue['id']}|{minutes}:{seconds:02}|{cue['ja']}{unsure}\n")
    print(f"{len(cues)} cues from {len(audio) / SAMPLE_RATE / 60:.1f} minutes in {time.time() - began:.0f}s")


if __name__ == "__main__":
    main()
