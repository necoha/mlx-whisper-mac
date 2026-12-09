from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

import gui
from speaker_diarization import DIARIZATION_MODEL, SpeakerTurn, diarize_audio


class DiarizationIntegrationTest(unittest.TestCase):
    def test_streaming_preserves_absolute_times_and_final_buffered_output(self):
        model = Mock()
        chunk_lengths = []

        def generate_stream(chunks, sample_rate):
            self.assertEqual(sample_rate, 16000)
            for index, chunk in enumerate(chunks):
                chunk_lengths.append(len(chunk))
                yield SimpleNamespace(segments=(
                    [SpeakerTurn(0, 5, 6)] if index == 2 else []
                ))
            yield SimpleNamespace(segments=[
                SpeakerTurn(5, 11.08, 7), SpeakerTurn(11.08, 11.16, 7),
            ])

        model.generate_stream.side_effect = generate_stream
        with patch("mlx_audio.vad.load", return_value=model) as load, \
                patch("mlx.core.clear_cache"), redirect_stdout(io.StringIO()):
            turns = diarize_audio(np.zeros(11 * 16000, dtype=np.float32))
        self.assertEqual(turns, [SpeakerTurn(0, 5, 6), SpeakerTurn(5, 11, 7)])
        self.assertEqual(chunk_lengths, [80000, 80000, 16000])
        load.assert_called_once_with(DIARIZATION_MODEL, strict=True)
        model.set_streaming_config.assert_called_once_with("offline")

    def test_final_buffered_inference_error_is_not_silenced(self):
        model = Mock()

        def generate_stream(chunks, sample_rate):
            for chunk in chunks:
                yield SimpleNamespace(segments=[])
            raise RuntimeError("Final flush failed")

        model.generate_stream.side_effect = generate_stream
        with patch("mlx_audio.vad.load", return_value=model), \
                patch("mlx.core.clear_cache") as clear_cache, \
                redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "Final flush failed"):
            diarize_audio(np.zeros(16000, dtype=np.float32))
        clear_cache.assert_called_once()

    def test_worker_opt_in_and_error_reporting(self):
        result = {
            "text": " Hello",
            "segments": [{
                "start": 0, "end": 1, "text": " Hello",
                "words": [{"start": 0, "end": 1, "word": " Hello"}],
            }],
        }
        for enabled in (False, True):
            with self.subTest(enabled=enabled), \
                    patch.object(gui.mlx_whisper, "transcribe", return_value=result) as transcribe, \
                    patch("mlx_whisper.audio.load_audio", return_value="decoded") as decode, \
                    patch.object(gui, "diarize_audio", return_value=[SpeakerTurn(0, 1, 0)]) as diarize, \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                messages = queue.Queue()
                gui.transcription_worker(messages, "audio.m4a", "model", "en", "English", enabled)
                final = list(messages.queue)[-1]
                self.assertEqual(final[0], "success")
                self.assertEqual(final[1][0], result["text"])
                if enabled:
                    decode.assert_called_once_with("audio.m4a")
                    diarize.assert_called_once_with("decoded")
                    self.assertTrue(transcribe.call_args.kwargs["word_timestamps"])
                    self.assertIn("Speaker 1: Hello", final[1][3])
                else:
                    decode.assert_not_called()
                    diarize.assert_not_called()
                    self.assertNotIn("word_timestamps", transcribe.call_args.kwargs)
                    self.assertEqual(transcribe.call_args.kwargs["audio"], "audio.m4a")
                    self.assertIsNone(final[1][3])
        with patch("mlx_whisper.audio.load_audio", return_value="decoded"), \
                patch.object(gui, "diarize_audio", side_effect=RuntimeError("Model unavailable")), \
                patch.object(gui.mlx_whisper, "transcribe") as transcribe, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            messages = queue.Queue()
            gui.transcription_worker(messages, "audio.mov", "model", None, "Auto", True)
            self.assertEqual(list(messages.queue)[-1],
                             ("error", "Speaker diarization failed: Model unavailable"))
            transcribe.assert_not_called()

    def test_missing_dependency_is_actionable(self):
        with patch.dict("sys.modules", {"mlx_audio.vad": None}), \
                self.assertRaisesRegex(RuntimeError, "Install requirements.txt"):
            diarize_audio(np.zeros(16000, dtype=np.float32))

    def test_download_error_points_to_speaker_model(self):
        app = SimpleNamespace(
            model_var=Mock(get=Mock(return_value="whisper-model")),
            log_message=Mock(), file_queue=["audio.wav"], process_next_in_queue=Mock(),
        )
        with patch.object(gui.messagebox, "showerror") as error:
            gui.App.handle_error(app, "Speaker diarization failed: Expecting value")
        self.assertIn(gui.DIARIZATION_MODEL, error.call_args.args[1])
        self.assertNotIn("whisper-model", error.call_args.args[1])

    def test_outputs_and_result_tab_for_each_option(self):
        for timestamps in (False, True):
            for speakers in (None, "[00:00:00 - 00:00:01] Speaker 1: Hello\n", ""):
                with self.subTest(timestamps=timestamps, speakers=speakers), \
                        tempfile.TemporaryDirectory() as tmp, \
                        patch.object(gui.messagebox, "showinfo"), \
                        patch.object(gui.messagebox, "showerror") as error:
                    app = SimpleNamespace(
                        file_queue=[str(Path(tmp) / "sample.mov")],
                        batch_total_duration=0, batch_total_files=1,
                        batch_timestamps_enabled=timestamps,
                        log_message=Mock(), show_transcription_result=Mock(),
                        process_next_in_queue=Mock(),
                    )
                    gui.App.handle_success(app, (" Hello", [(0, 1, "Hello")], 2, speakers))
                    self.assertEqual((Path(tmp) / "sample.txt").read_text(), " Hello")
                    self.assertEqual((Path(tmp) / "sample.timestamps.txt").exists(), timestamps)
                    self.assertEqual((Path(tmp) / "sample.speakers.txt").exists(), speakers is not None)
                    if speakers is not None:
                        self.assertEqual((Path(tmp) / "sample.speakers.txt").read_text(), speakers)
                    expected = speakers if speakers is not None else (
                        "[00:00:00 - 00:00:01] Hello\n" if timestamps else " Hello"
                    )
                    app.show_transcription_result.assert_called_once_with(expected)
                    app.process_next_in_queue.assert_called_once()
                    self.assertEqual(app.file_queue, [])
                    error.assert_not_called()

    def test_diarization_setting_restored_before_model_saves_config(self):
        for saved in (None, False, True):
            with self.subTest(saved=saved), tempfile.TemporaryDirectory() as tmp:
                config_path = Path(tmp) / "config.json"
                config = {"last_model": "model", "timestamps_enabled": False}
                if saved is not None:
                    config["diarization_enabled"] = saved
                config_path.write_text(json.dumps(config))
                app = SimpleNamespace(
                    last_model_dir=tmp,
                    model_var=Mock(get=Mock(return_value="model")),
                    model_select_menu=SimpleNamespace(_values=["model"]),
                    timestamps_var=Mock(get=Mock(return_value=True)),
                    diarization_var=Mock(get=Mock(return_value=False)),
                )
                app.timestamps_var.set.side_effect = lambda value: setattr(
                    app.timestamps_var.get, "return_value", value)
                app.diarization_var.set.side_effect = lambda value: setattr(
                    app.diarization_var.get, "return_value", value)
                app.on_model_change = lambda _: gui.App.save_config(app)
                with patch.object(gui, "CONFIG_FILE", str(config_path)):
                    gui.App.load_config(app)
                restored = json.loads(config_path.read_text())
                self.assertEqual(restored["diarization_enabled"], saved is True)
                self.assertFalse(restored["timestamps_enabled"])

    def test_stop_resets_options_and_cancels_pending_poll(self):
        app = SimpleNamespace(
            is_transcribing=True, queue_after_id="poll",
            after_cancel=Mock(), transcribe_button=Mock(), browse_button=Mock(),
            timestamps_checkbox=Mock(), diarization_checkbox=Mock(), progress_bar=Mock(),
            start_transcription_thread=Mock(),
        )
        gui.App.reset_ui(app)
        app.after_cancel.assert_called_once_with("poll")
        app.diarization_checkbox.configure.assert_called_once_with(state="normal")
        self.assertIsNone(app.queue_after_id)
        self.assertFalse(app.is_transcribing)


if __name__ == "__main__":
    unittest.main()
