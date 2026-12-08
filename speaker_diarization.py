"""Local speaker activity detection and alignment with Whisper words."""

from bisect import bisect_right
from dataclasses import dataclass
from math import isclose, isfinite
from typing import TYPE_CHECKING, NotRequired, Sequence, TypedDict
import warnings

from transcript_timestamps import format_timestamp

if TYPE_CHECKING:
    import numpy as np

DIARIZATION_MODEL = "mlx-community/diar_streaming_sortformer_4spk-v2.1-fp16"


class WhisperWord(TypedDict):
    start: float
    end: float
    word: str


class WhisperSegment(TypedDict):
    start: float
    end: float
    text: str
    words: NotRequired[list[WhisperWord]]


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    speaker: int


def _validate_interval(start: float, end: float) -> None:
    if not isfinite(start) or not isfinite(end) or start < 0 or end < start:
        raise ValueError(f"Invalid audio interval: {start} - {end}")


def diarize_audio(audio: "np.ndarray") -> list[SpeakerTurn]:
    """Process 16 kHz mono audio in short chunks with a shared speaker cache."""
    try:
        import mlx.core as mx
        from mlx_audio.vad import load
    except ImportError as exc:
        raise RuntimeError(
            "Speaker diarization requires mlx-audio. Install requirements.txt "
            "with uv, or use an app build that includes speaker diarization."
        ) from exc

    print(f"Loading speaker model ({DIARIZATION_MODEL})...")
    print("The model is downloaded on first use; recordings stay on this Mac.")
    model = load(DIARIZATION_MODEL, strict=True)
    turns = []
    try:
        frame_duration = (
            model.config.processor_config.hop_length
            * model.config.fc_encoder_config.subsampling_factor
        ) / 16000
        state = model.init_streaming_state()
        chunk_samples = 5 * 16000
        for start in range(0, len(audio), chunk_samples):
            chunk = audio[start:start + chunk_samples]
            chunk_start, chunk_end = start / 16000, (start + len(chunk)) / 16000
            # feed() counts padded frames. Use the audio sample clock, not that
            # rounded frame clock, to avoid accumulating timestamp drift.
            offset = chunk_start - state.frames_processed * frame_duration
            result, state = model.feed(chunk, state, sample_rate=16000)
            for segment in result.segments:
                turn_start = max(chunk_start, float(segment.start) + offset)
                turn_end = min(chunk_end, float(segment.end) + offset)
                if turn_end > turn_start:
                    turns.append(SpeakerTurn(turn_start, turn_end, int(segment.speaker)))
            print(
                f"  Speaker analysis: {chunk_end:.1f}/{len(audio) / 16000:.1f}s"
            )
    finally:
        del model
        mx.clear_cache()
    print(f"Speaker diarization complete: {len({turn.speaker for turn in turns})} speakers.")
    return turns


def format_speaker_transcript(
    segments: Sequence[WhisperSegment], turns: Sequence[SpeakerTurn]
) -> str:
    """Assign words by greatest overlapping activity; ties/no match are Unknown."""
    intervals: dict[int, list[SpeakerTurn]] = {}
    for turn in sorted(turns, key=lambda item: (item.start, item.end, item.speaker)):
        _validate_interval(turn.start, turn.end)
        if turn.speaker not in range(4):
            raise ValueError(f"Invalid Sortformer speaker ID: {turn.speaker}")
        if turn.end == turn.start:
            continue
        speaker_turns = intervals.setdefault(turn.speaker, [])
        if speaker_turns and turn.start <= speaker_turns[-1].end:
            previous = speaker_turns[-1]
            speaker_turns[-1] = SpeakerTurn(
                previous.start, max(previous.end, turn.end), turn.speaker
            )
        else:
            speaker_turns.append(turn)
    labels = {speaker: f"Speaker {i + 1}" for i, speaker in enumerate(intervals)}

    def label_for(start: float, end: float) -> str:
        scores = {}
        for speaker, activity in intervals.items():
            index = bisect_right(activity, start, key=lambda turn: turn.end)
            overlap = 0.0
            for position in range(index, len(activity)):
                turn = activity[position]
                if start == end:
                    if turn.start <= start < turn.end:
                        overlap = 1.0
                    break
                if turn.start >= end:
                    break
                overlap += max(0.0, min(end, turn.end) - max(start, turn.start))
            if overlap > 0:
                scores[speaker] = overlap
        if not scores:
            return "Unknown"
        best = max(scores.values())
        winners = [speaker for speaker, score in scores.items() if isclose(score, best)]
        return labels[winners[0]] if len(winners) == 1 else "Unknown"

    lines = []
    unknown_count = 0
    for segment in segments:
        if not segment["text"].strip():
            continue
        words = segment.get("words", [])
        # Retain all text if Whisper cannot provide usable word boundaries.
        word_text = "".join(word["word"] for word in words)
        if not words or "".join(word_text.split()) != "".join(segment["text"].split()):
            warnings.warn(
                "Word timestamps unavailable or incomplete; using segment-level "
                "speaker alignment for this segment.",
                RuntimeWarning,
            )
            words = [WhisperWord(
                start=segment["start"], end=segment["end"], word=segment["text"]
            )]

        groups: list[tuple[float, float, str, str]] = []
        for word in words:
            start, end, text = float(word["start"]), float(word["end"]), word["word"]
            _validate_interval(start, end)
            label = label_for(start, end)
            if groups and groups[-1][2] == label:
                group_start, group_end, _, group_text = groups[-1]
                groups[-1] = (group_start, max(group_end, end), label, group_text + text)
            else:
                groups.append((start, end, label, text))
        for start, end, label, text in groups:
            if text.strip():
                lines.append(
                    f"[{format_timestamp(start)} - {format_timestamp(end)}] "
                    f"{label}: {text.strip()}"
                )
                unknown_count += label == "Unknown"
    if unknown_count:
        warnings.warn(
            f"{unknown_count} transcript intervals have no unambiguous speaker; "
            "labelled Unknown.",
            RuntimeWarning,
        )
    return "\n".join(lines) + "\n" if lines else ""
