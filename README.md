# subtitle-japanese-go

There's a lot of great Go content in Japanese, and not much of it has English subtitles. This is a skill for coding agents like Claude Code and Codex that makes them for you.

[Whisper](https://github.com/SYSTRAN/faster-whisper) transcribes the commentary on your computer, then your agent translates it. It knows Go terms, fixes the ones Whisper tends to mishear, and turns coordinates like 12の六 into M14.

The subtitles won't be perfect, but they should be good enough to follow the commentary.

## Setup

You'll need [uv](https://docs.astral.sh/uv/), [FFmpeg](https://ffmpeg.org/), and preferably an NVIDIA GPU. It works without one, just slower: a 90-minute video takes around 30 minutes to transcribe on a fast CPU, compared to 5 minutes on an RTX 5070 Ti. With that GPU, the whole process takes about 10 minutes, including translation.

For Claude Code:

```bash
git clone https://github.com/JDNdeveloper/subtitle-japanese-go.git ~/.claude/skills/subtitle-japanese-go
```

For Codex, clone it to `~/.agents/skills/subtitle-japanese-go` instead.

## Usage

Just ask:

> Subtitle the Go video at ~/Videos/game.mp4

You'll get English and Japanese `.srt` files next to the video, which most players pick up automatically (e.g. Plex, VLC).

The audio stays on your computer, but the transcript and a few video frames go to whichever AI model your agent uses.

## Contributing

I've only used this on Linux (WSL) with an NVIDIA GPU. If you'd like to add and test support for something else, like Apple Silicon or AMD, feel free to open a PR. Additions to the list of misheard Go terms are welcome too!

## A note on copyright

Subtitles may be covered by the original video's copyright, so check before sharing them.

## License

[MIT](LICENSE.md)
