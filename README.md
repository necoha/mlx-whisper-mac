# MLX Whisper Transcriber for macOS

A standalone macOS GUI application for OpenAI's Whisper model, optimized for Apple Silicon using [MLX](https://github.com/ml-explore/mlx).

![App Icon](icon_master.png)

## Quick Start

### 1. Install Homebrew
If you don't have Homebrew installed, open **Terminal** and run:
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

### 2. Install FFmpeg
This application requires FFmpeg for audio processing. Run this command in Terminal:
```bash
brew install ffmpeg
```

### 3. Download & Install
1. Go to the [Releases page](https://github.com/necoha/mlx-whisper-mac/releases).
2. Download the latest `MLXWhisperTranscriber.dmg`.
3. Open the DMG file and drag the app to your **Applications** folder.

### 4. Run the App
Open `MLXWhisperTranscriber` from your Applications folder.
*   **Note**: The first time you transcribe, the app will download the necessary model files. This may take a few minutes depending on your internet connection.

---

## Features

*   **Apple Silicon Optimized**: Runs locally on your Mac's GPU/NPU using MLX.
*   **Offline Capable**: Supports loading models from local folders (great for corporate environments).
*   **User Friendly**: Simple GUI with drag-and-drop support.
*   **Language Support**: Auto-detection or manual selection (English, Japanese, etc.).
*   **Timestamped Transcripts**: With **Timestamps** enabled (default), the app also saves `<audio>.timestamps.txt` with lines like `[00:00:04 - 00:00:08] text`. The plain `<audio>.txt` is always saved.
*   **Speaker Diarization**: Optionally label speech with up to four anonymous speakers, entirely on your Mac. Disabled by default.
*   **Progress Tracking**: Real-time logs and progress bar.

### Speaker Diarization

Enable **Speaker Diarization (up to 4)** before starting a batch. The setting is remembered.
The first use downloads [Streaming Sortformer v2.1 (FP16)](https://huggingface.co/mlx-community/diar_streaming_sortformer_4spk-v2.1-fp16);
later runs reuse the Hugging Face cache. Recordings are not uploaded.

The app additionally writes `<audio>.speakers.txt` and shows it in the **Result** tab:

```text
[00:00:00 - 00:00:05] Speaker 1: Good morning everyone.
[00:00:12 - 00:00:17] Speaker 2: Thank you for the introduction.
[00:00:25 - 00:00:30] Speaker 1: Welcome back.
```

- Plain `<audio>.txt` retains its existing format. **Timestamps** independently controls `<audio>.timestamps.txt`; speaker output always includes timestamps.
- Labels are assigned in order of first detected speech and reset for each file. They are not real names or identities shared between recordings.
- Whisper word timestamps are used to split text at speaker changes. The speaker with the most overlapping activity is chosen; unmatched or tied activity is labelled **Unknown** and logged. If word timestamps are missing/incomplete, segment-level alignment is used with a warning.
- Both recognition and speaker boundaries are estimates. Short utterances, background noise, overlapping speech, and more than four speakers can be mislabelled. This does not isolate voices into separate audio tracks.
- The model processes five-second chunks with a shared speaker cache and sample-clock timestamp correction. Inference memory is bounded by the chunk/cache, but the decoded recording is still held in memory for Whisper.
- Options are fixed for the duration of a batch; **Stop Transcription** cancels model loading/inference as well. Diarization failures report an error, not a successful speaker transcript.
- Existing output files with the same name are overwritten when generated. Disabling an option does not delete a file from an earlier run.

The model weights are subject to the [NVIDIA Open Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/),
as specified by the [upstream model card](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2.1).
They are downloaded separately, not bundled under this project's MIT license. MLX Audio code is MIT-licensed.

## Models

### Automatic Download
By default, the application automatically downloads the selected model from Hugging Face when you first use it. The models are cached locally for future use.

### Manual Download (Offline Mode)
If you are in an environment with restricted internet access (e.g., corporate firewall) or want to manage models manually:

1.  Visit the [Hugging Face repository](https://huggingface.co/mlx-community) for the desired model (e.g., `mlx-community/whisper-large-v3`).
2.  Download all files in the repository (or clone it) to a local folder.
    *   Ensure `config.json`, `model.safetensors` (or `weights.npz`), and `tokenizer.json` are included.
3.  In the app, click the **"Load Local..."** button (green button).
4.  Select the folder where you downloaded the model files.

## For Developers

### Run from Source

1.  **Install uv** (Fast Python package manager):
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

2.  **Clone and Setup**:
    ```bash
    git clone https://github.com/necoha/mlx-whisper-mac.git
    cd mlx-whisper-mac
    
    # Create virtual environment and install dependencies
    uv venv
    source .venv/bin/activate
    uv pip install -r requirements.txt
    ```

3.  **Run the App**:
    ```bash
    python gui.py
    ```

4.  **Run Tests**:
    ```bash
    python -m unittest discover -s tests
    ```

Speaker support uses the tested `mlx-audio==0.4.0` API; its dependencies require MLX 0.30.3 or newer
for a source installation. Run the app and tests with `uv run --no-project python ...` in the
activated environment. First-use downloads require internet access; after both models are cached,
`HF_HUB_OFFLINE=1 uv run --no-project python gui.py` runs without contacting Hugging Face.
If the Hugging Face Xet download transport returns HTTP 403, try the supported HTTP transport:
`HF_HUB_DISABLE_XET=1 uv run --no-project python gui.py`.

Verification covers synthetic two-voice audio and batch/cancellation behavior on Apple Silicon.
The bundled macOS 15 MLX fallback is retained; using it on the development host does not replace
testing on an actual macOS 15 machine.

### Build Standalone App

To package the application into a standard macOS `.app` bundle:

1.  Follow the "Run from Source" steps to set up your environment.
2.  Run the build script:
    ```bash
    python build.py
    ```
3.  The application/DMG will be created in the `dist/` folder.

The build includes the dynamically loaded Sortformer architecture. Model weights remain in the
user's Hugging Face cache and are not embedded in the application.

## Troubleshooting

*   **"FFmpeg not found"**: Make sure you installed it with `brew install ffmpeg`. The app looks in `/opt/homebrew/bin`.
*   **"App is damaged"**: If you see this error, it usually means the app wasn't signed or notarized correctly, or was modified. Try downloading the latest official release.

## Author

**necoha** - [GitHub](https://github.com/necoha)

## License

MIT

