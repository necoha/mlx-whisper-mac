"""Helpers for timestamped transcript output."""


def format_timestamp(seconds):
    """Format seconds as HH:MM:SS, discarding fractional seconds."""
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def simplify_segments(segments):
    """Convert Whisper segments to picklable (start, end, text) tuples, skipping empty text."""
    simplified = []
    for segment in segments or []:
        text = str(segment.get("text", "")).strip()
        if text:
            simplified.append((float(segment["start"]), float(segment["end"]), text))
    return simplified


def format_timestamped_transcript(segments):
    """Return one "[HH:MM:SS - HH:MM:SS] text" line per (start, end, text) segment."""
    lines = [
        f"[{format_timestamp(start)} - {format_timestamp(end)}] {text}"
        for start, end, text in segments
    ]
    return "\n".join(lines) + "\n" if lines else ""
