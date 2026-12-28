# Voice test inputs

These are synthetic English speech clips generated with FFmpeg's Flite filter, rms voice. No recordings from a user are used. The samples are mono signed 16-bit little-endian PCM at 16 kHz. They say "Hey Orbit", "Open calculator" and "Hey Robert". They are test data and are excluded from the application.

The Windows installation check passes the clips to the installed local decoder without using the runner's microphone. The test expects no activation for the near miss, activation for the wake phrase, an editable command after the listening cue and automatic return to wake detection.

For v1.3 the packaged check also plays combined.pcm (“Hey Orbit open calculator”, rms) and lesson.pcm (“Explain the difference between a list and a tuple in Python”, slt). Both are synthetic speech using the same format.

Run the additional five-sentence comparison with a compatible Python environment, FFmpeg with Flite, and the installed voice packs.

    python tests/evaluate_speech.py

Use --pack to point to an unpacked Vosk directory and --enhanced for the Moonshine directory. For a non-Windows development machine install the matching native sherpa-onnx 2.0.4 package and use the Vosk 0.3.45 library for that system. The evaluator sends synthetic speech through the same dictation session and scores both results against the same text. The score counts exact word sequences, ignoring case and punctuation. Variations in word segmentation count as errors. This comparison bypasses wake detection. No audio recording or microphone is needed.

The 1.5.0 confirmation tests use three more Flite rms clips in the same format. “Yes confirm” must pass both decoders. “Cancel” and the near miss “yesterday” must never approve an action.

For the 32-clip command and dictation comparison, run `python tests/compare_models.py standard`, then replace `standard` with `moonshine` or `whisper`. Use `--pack` for the Vosk pack and `--model-dir` for the second model directory. This test uses no saved spelling replacements. It ignores punctuation, spaces and capitalization and treats “twenty” and “20” as equivalent. Reported elapsed time covers processing prerecorded blocks as fast as possible, excluding model loading. It does not measure real-time microphone latency, wake recognition, approval or speaker playback.
