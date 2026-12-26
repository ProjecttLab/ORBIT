# Voice test inputs

These are synthetic English speech clips generated with FFmpeg's Flite filter, rms voice. No recordings from a user are used. The samples are mono signed 16-bit little-endian PCM at 16 kHz. They say "Hey Orbit", "Open calculator" and "Hey Robert". They are test data and are excluded from the application.

The Windows installation check passes the clips to the installed local decoder without using the runner's microphone. The test expects no activation for the near miss, activation for the wake phrase, an editable command after the listening cue and automatic return to wake detection.
