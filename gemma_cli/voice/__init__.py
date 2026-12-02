"""Voice mode: talk to the agent instead of typing.

  /voice       push-to-talk. Hold SPACE and talk; the words appear in the
               terminal as you speak, and you send them with Enter. (On macOS
               and Linux a terminal can't see a key being released, so a short
               tap starts and a second tap stops; holding works too.)
  /voice auto  hands-free. Just talk; a pause ends the turn, and the answer is
               read out over the speakers.

Everything runs on this machine: faster-whisper turns speech into text, webrtcvad
decides where an utterance ends, and the OS's own voice (SAPI on Windows, `say`
on macOS, espeak on Linux) reads the reply. The model itself can be anywhere
`ollama_url` points.

The audio packages are optional (`pip install "local-intelligence[voice]"`);
nothing here is imported until /voice runs.
"""
