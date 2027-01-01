#!/usr/bin/env python3
"""Combines cues.json with a translation file into matching .ja.srt and .en.srt files, and reports problems.

Each translation line is one of:
    12|English text
    12-13|English text covering both cues
    12|English text|corrected Japanese text
    12|-                  (drops the cue, for invented or meaningless text)
A Japanese coordinate in braces, such as {16-4}, becomes its Western form (Q16) in the English text.
Blank lines and lines starting with # are ignored.

Each line of the optional replacements file is misheard|correct, and applies to Japanese text that the translation file
does not correct.
"""

import argparse
import json
import re
import sys
import textwrap

LINE_WIDTH = 42
TARGET_CHARACTERS_PER_SECOND = 17
MAX_CHARACTERS_PER_SECOND = 25
MIN_SECONDS = 1.2
GAP_SECONDS = 0.05
MAX_SECONDS = 8.0
COLUMN_LETTERS = "ABCDEFGHJKLMNOPQRST"
LINE_PATTERN = re.compile(r"(\d+)(?:-(\d+))?\|([^|]*)(?:\|([^|]*))?")


def western_coordinate(match):
    column, row = int(match[1]), int(match[2])
    if not (1 <= column <= 19 and 1 <= row <= 19):
        return match[0]
    return f"{COLUMN_LETTERS[column - 1]}{20 - row}"


def read_replacements(path):
    """Returns (misheard, correct) pairs, longest first so that a short entry cannot break up a longer one."""
    pairs = []
    with open(path, encoding="utf-8") as file:
        for number, line in enumerate(file, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            misheard, separator, correct = line.partition("|")
            if not misheard or not separator or "|" in correct:
                sys.exit(f"{path} line {number}: expected misheard|correct, got {line!r}")
            pairs.append((misheard, correct))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def timestamp(seconds):
    milliseconds = round(seconds * 1000)
    return (f"{milliseconds // 3600000:02}:{milliseconds // 60000 % 60:02}:"
            f"{milliseconds // 1000 % 60:02},{milliseconds % 1000:03}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cues")
    parser.add_argument("translation")
    parser.add_argument("output_base", help="Output path without the .en.srt or .ja.srt suffix")
    parser.add_argument("--partial", action="store_true", help="Allow cues after the last translated one to be missing")
    parser.add_argument("--replacements", help="File of misheard|correct lines for the Japanese subtitles")
    args = parser.parse_args()
    replacements = read_replacements(args.replacements) if args.replacements else []

    with open(args.cues, encoding="utf-8") as file:
        cues = {cue["id"]: cue for cue in json.load(file)}
    errors, warnings, rows, covered = [], [], [], set()
    with open(args.translation, encoding="utf-8") as file:
        for number, line in enumerate(file, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = LINE_PATTERN.fullmatch(line)
            if not match:
                errors.append(f"line {number}: cannot parse {line!r}")
                continue
            first, last = int(match[1]), int(match[2] or match[1])
            ids = range(first, last + 1)
            invalid = [i for i in ids if i not in cues or i in covered]
            if invalid or not ids:
                errors.append(f"line {number}: unknown, repeated, or reversed cue {invalid or line!r}")
                continue
            covered.update(ids)
            english = re.sub(r"\{(\d+)-(\d+)\}", western_coordinate, match[3].strip())
            if "{" in english:
                errors.append(f"line {number}: invalid coordinate in {english!r}")
                continue
            if english == "-":
                continue
            if not english:
                errors.append(f"line {number}: empty translation")
                continue
            japanese = (match[4] or "").strip()
            if not japanese:
                japanese = "".join(cues[i]["ja"] for i in ids)
                for misheard, correct in replacements:
                    japanese = japanese.replace(misheard, correct)
            rows.append({"id": first, "start": cues[first]["start"], "end": cues[last]["end"],
                         "en": english, "ja": japanese})

    limit = max(covered, default=0) if args.partial else max(cues, default=0)
    missing = [i for i in cues if i <= limit and i not in covered]
    if missing:
        errors.append(f"untranslated cues: {missing}")
    if errors:
        sys.exit("\n".join(errors))

    rows.sort(key=lambda row: row["start"])
    for row, following in zip(rows, rows[1:] + [None]):
        wanted = max(row["end"], row["start"] + max(MIN_SECONDS, len(row["en"]) / TARGET_CHARACTERS_PER_SECOND))
        latest = following["start"] - GAP_SECONDS if following else wanted
        row["end"] = min(wanted, latest, row["start"] + MAX_SECONDS)
        seconds = row["end"] - row["start"]
        place = f"cue {row['id']} at {timestamp(row['start'])}"
        if seconds < 0.3:
            warnings.append(f"{place}: shown for only {seconds:.2f}s, merge it with a neighbour: {row['en']}")
        elif len(row["en"]) / seconds > MAX_CHARACTERS_PER_SECOND:
            warnings.append(f"{place}: {len(row['en']) / seconds:.0f} characters per second: {row['en']}")
        if len(textwrap.wrap(row["en"], LINE_WIDTH)) > 2:
            warnings.append(f"{place}: more than two lines: {row['en']}")
        row["end"] = max(row["end"], row["start"] + 0.1)

    for language in ("ja", "en"):
        with open(f"{args.output_base}.{language}.srt", "w", encoding="utf-8") as file:
            for index, row in enumerate(rows, 1):
                text = row["ja"] if language == "ja" else "\n".join(textwrap.wrap(row["en"], LINE_WIDTH))
                file.write(f"{index}\n{timestamp(row['start'])} --> {timestamp(row['end'])}\n{text}\n\n")
    print("\n".join(warnings))
    print(f"{len(rows)} subtitles written, {len(cues) - len(rows)} cues merged or dropped, {len(warnings)} warnings")


if __name__ == "__main__":
    main()
