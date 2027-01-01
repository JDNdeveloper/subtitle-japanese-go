---
name: subtitle-japanese-go
description: Create English and Japanese subtitles for Japanese Go (囲碁) videos, using local Whisper transcription and agent translation. Use when asked to subtitle, transcribe, or translate a Japanese Go video.
---

# Subtitle Japanese Go videos

Each video gets `<video name>.ja.srt` and `<video name>.en.srt` beside it. Never modify, move, or delete the video. "Good enough to follow the commentary" is the quality target, so do not polish endlessly.

Requires `uv`, `ffmpeg`, and ideally an NVIDIA GPU with about 5 GB of free memory. Without one, transcription runs on the CPU and is much slower. The first run downloads about 3 GB for the Whisper model. On Windows, run everything inside WSL.

`<skill>` below is the directory containing this file. Keep intermediate files in a temporary work directory per video.

Run the whole flow for every new video without pausing for confirmation. The only reasons to stop and ask are a damaged video (step 1) and names that cannot be found (step 2).

## 1. Check the input

Skip partial downloads (`.crdownload`, `.part`) and videos that already have an `.en.srt`. Confirm the duration with `ffprobe`.

Downloads are sometimes corrupt partway through, so decode the whole file in parallel 15-minute sections. Every count must be 0. Lower `-P` on a computer with few cores:

```bash
video="<video>"
duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$video")
seq 0 900 "${duration%.*}" | xargs -P 7 -I {} bash -c 'echo "$1 $(ffmpeg -nostdin -nostats -loglevel error -threads 3 -ss "$1" -t 905 -i "$2" -f null - 2>&1 | wc -l)"' _ {} "$video"
```

If a section has errors, tell the user which part is damaged and ask whether they want to download it again before continuing.

## 2. Read the names

Use any names and details that the user or another skill has already supplied. Get the rest from the title cards, which are usually in the first few minutes. Adjust the 240-second window to suit the video:

```bash
ffmpeg -loglevel error -t 240 -i <video> -vf "fps=1/15,scale=480:-1,tile=4x4" -frames:v 1 <work>/intro.png
```

View the image and note the players (and who is Black), commentator, host, and anyone else who is named. Sample more frames if a card is missing. If the video has no title cards, use its title or description, and ask the user only when those do not name the players.

Never take names from the transcription. Look up a name's reading when unsure, because kanji readings are ambiguous.

## 3. Transcribe

```bash
uv run --script <skill>/scripts/transcribe.py <video> <work> --names 山田太郎、佐藤花子
```

Run it in the background. It takes roughly 5 minutes for a 90-minute video on an RTX 5070 Ti, or 30 minutes on a fast desktop CPU (Ryzen 9 7900). It uses an NVIDIA GPU if there is one, and `--device cpu` or `--device cuda` overrides that. Transcribe the next video while translating the current one, but run only one transcription at a time.

It writes `cues.json` and `cues.txt`. Each `cues.txt` line is `id|minute:second|Japanese`, and words after `?` are ones Whisper was unsure of.

## 4. Translate

Read all of `cues.txt`, then write `<work>/translation.txt` in chunks of about 200 cues, in this format:

```
12|English text
13-14|English text covering both cues
15|English text|corrected Japanese text
16|-
```

-   Cover every cue exactly once. Use `-` only for invented or meaningless text. Check a frame before dropping a line that seems out of place, such as an emergency alert, because it may be real.
-   Merge cues when a sentence is split awkwardly, up to about 7 seconds. Keep each subtitle under 84 characters.
-   Translate meaning, not word order. The commentators are conversational, so the English is too.
-   Use context to repair mishearings, and give the corrected Japanese for clear ones.
-   When a line stays unclear, sample a frame at that time to see the board. Otherwise translate it loosely rather than inventing detail.

### Style

-   Keep Go terms that English-speaking players use: sente, gote, hane, atari, ko, joseki, aji, moyo, tenuki, dame, komi, miai, sabaki, tesuji, semeai.
-   Translate the rest: カタツキ shoulder hit, ノゾキ peep, トビ jump, ケイマ knight's move, コスミ diagonal move, ツケ attach, ノビ extend, ツギ connect, キリ cut, オサエ block, ハイ crawl, 厚み thickness, 地 territory, ヨセ endgame, モタレ leaning attack, シノギ making life under attack, シチョウ ladder, 目 eye or point, 利かし forcing move, 味 aji, 形勢 the position or who is ahead, 本手 the honest move, 急所 vital point.
-   Write a called coordinate in braces as column-row, such as `{12-6}` for 12の六. The build script converts it to Western style (M14).
-   Use surnames only, without "-san".
-   Keep clock countdowns and time announcements, such as byo-yomi (秒読み) or a thinking period (考慮時間).

### Common mishearings

| Whisper | Meaning |
|---|---|
| ゴロ時間, コロジカン, 交流時間 | 考慮時間 (thinking period) |
| 五分, 5分 after a player's name | 五段 (5 dan) |
| 貼ったら, 張ったら | 這ったら (if Black or White crawls) |
| 持たれて | モタレて (leaning) |
| 小隅 | コスミ (diagonal move) |
| 片付き | カタツキ (shoulder hit) |
| 一番損, 地場損 | 地は損 (a loss in territory) |
| 地線, 次戦, 実勢 | 実戦 (in the game) |
| 後方材, 交際 | コウ材 (ko threat) |
| 小立て | コウ立て (ko threat) |
| 良好 | 両コウ (double ko) |
| 関, 石器 | セキ (seki) |
| 黒字, 白字 | 黒地, 白地 (Black's or White's territory) |
| クラフト, クラフ | グラフ (the win rate graph) |
| 処理率, 初立 | 勝率 (win rate) |
| 行って行って | 一手一手 (every single move) |
| 主張 | シチョウ (ladder) |
| 両渡り | 両アタリ (double atari) |
| 悪臭, 握手, 悪心 | 悪手 (bad move) |
| 当て込み | アテコミ (bump tesuji) |
| 具形 | 愚形 (clumsy shape) |
| 一拳, 一見 | 一間 (one-space, as in 一間トビ) |
| 二剣, 二拳 | 二間 (two-space, as in 二間ビラキ) |
| 具詰み, 具積み, ぐずみ | グズミ (empty triangle move) |
| 賭け, 掛け | カケ (cap or net) |
| 駆け継ぎ | カケツギ (hanging connection) |
| 下駄 | ゲタ (net) |
| 市長 | シチョウ (ladder) |
| オサエ対 | オサエ一手 (the block is the only move) |
| 続筋 | 俗筋 (crude move) |
| 大大ゲーバー, 大ゲーム | 大大ゲイマ, 大ゲイマ (huge or large knight's move) |
| 次, 次のギ after a move or coordinate | ツギ (connect) |
| 灰, 鳥 after a coordinate | ハイ (crawl), トリ (capture) |
| 一戦, 2戦, 3戦, 4戦 | 一線, 二線, 三線, 四線 (first to fourth line) |
| 他に石 | タネ石 (key cutting stones) |
| 二種, 2石, 西 | 二子 (two stones) |
| 聞き味, 聞いてる | 利き味, 利いてる (forcing moves, sente) |
| 食べ詰まり, 舐めが詰まる | ダメ詰まり, ダメが詰まる (short of liberties) |
| 背部合い | 攻め合い (semeai) |
| 古木 | 小目 (komoku) |
| オーバー | 大場 (big point) |
| 余生, 予選 | ヨセ (endgame) |
| 反目 | 半目 (half a point) |
| 同僚 | 投了 (resignation) |
| 第1回は | 第一感は (first instinct) |
| 期戦, 早期, 早後 | 棋戦, 早碁 (tournament, fast game) |
| ご視聴ありがとうございました during silence | Invented, drop it |

When a misheard Go term that is missing here becomes clear, suggest adding it in the final report. Suggest anything else only when it comes up in more than one video. Do not edit this file without the user's approval.

## 5. Build and check

```bash
python3 <skill>/scripts/build_srt.py <work>/cues.json <work>/translation.txt "<video path without its extension>" --replacements <work>/replacements.txt
```

`replacements.txt` fixes words that Whisper misheard repeatedly in this video, mostly the players' names. Each line is `misheard|correct`, such as `山駄太郎|山田太郎`. It applies only to Japanese text that the translation file does not already correct. Leave the option out when nothing needs fixing.

Use `--partial` to check chunks as you go. Errors (missing or repeated cues) stop the build and must be fixed. Fix warnings by merging cues or shortening the English, though a few fast lines are acceptable.

Finish one video completely before translating the next, so the user can start watching.

## 6. Finish

Delete the work directory. Report where the subtitles are, and the lines you were least sure of with their times.
