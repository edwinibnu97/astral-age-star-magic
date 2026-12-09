#!/usr/bin/env python3
"""Astral Age — original synth-pad soundtrack (numpy-vectorized).

60 seconds of slow New Age synth pads, generated from sine waves:
a calm chord progression (Cmaj7 -> Am7 -> Fmaj7 -> G7, 15 s each),
a low root drone, and a quiet high shimmer arpeggio. No samples, no
borrowed music — every sample is computed here.

Usage: python3 generate_audio.py [out.wav]
Writes 16-bit stereo WAV, 44100 Hz, 60 s.
"""
import sys
import wave

import numpy as np

SR = 44100
DUR = 60.0


def freq(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


# Chord progression: (root midi, [chord tone midis], seconds)
CHORDS = [
    (48, [48, 52, 55, 59, 64, 67], 15.0),   # Cmaj7: C E G B (+E G up top)
    (45, [45, 48, 52, 55, 60, 64], 15.0),   # Am7:   A C E G (+C E up top)
    (41, [41, 45, 48, 52, 57, 60], 15.0),   # Fmaj7: F A C E (+A C up top)
    (43, [43, 47, 50, 53, 59, 62], 15.0),   # G7:    G B D F (+B D up top)
]

# Shimmer arpeggio notes (high, quiet), one note every 2 s
SHIMMER = [76, 79, 83, 79, 81, 84, 81, 79,
           76, 79, 83, 88, 86, 83, 79, 76,
           77, 81, 84, 81, 79, 84, 86, 84,
           79, 83, 86, 83, 81, 79, 76, 74]


def adsr(n, attack, release):
    """Slow attack / slow release envelope over n samples, 0..1."""
    env = np.ones(n)
    a = int(attack * SR)
    r = int(release * SR)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] = np.linspace(1, 0, r)
    return env


def render():
    n = int(SR * DUR)
    out = np.zeros(n, dtype=np.float64)
    # --- pads: one chord per 15 s, crossfaded 4 s at each boundary
    for ci, (root, tones, length) in enumerate(CHORDS):
        start = int(ci * length * SR)
        m = int(length * SR)
        t = np.arange(m, dtype=np.float64) / SR
        env = adsr(m, 4.0, 4.0)
        chord = np.zeros(m)
        for midi in tones:
            f = freq(midi)
            chord += np.sin(2 * np.pi * f * t) * 0.55
            chord += np.sin(2 * np.pi * f * 2 * t + 0.4) * 0.12
            chord += np.sin(2 * np.pi * f * 1.005 * t) * 0.18
        chord += np.sin(2 * np.pi * freq(root - 12) * t) * 0.5
        out[start:start + m] += chord * env * 0.055
    # --- shimmer arpeggio: soft high notes, 2 s apart, gentle decay
    for k, midi in enumerate(SHIMMER):
        start = int(k * 2.0 * SR)
        m = int(2.0 * SR)
        if start + m > n:
            m = n - start
        t = np.arange(m, dtype=np.float64) / SR
        f = freq(midi)
        env = np.exp(-t * 1.6)
        trem = 0.85 + 0.15 * np.sin(2 * np.pi * 5.0 * t)
        out[start:start + m] += (np.sin(2 * np.pi * f * t)
                                 + 0.3 * np.sin(2 * np.pi * f * 2 * t)) \
            * env * trem * 0.045
    # --- normalize softly and write stereo (12 ms Haas delay, right ch)
    peak = float(np.max(np.abs(out)))
    gain = 0.82 / max(peak, 1e-9)
    delay = int(SR * 0.012)
    right = np.zeros(n)
    right[delay:] = out[:-delay]
    stereo = np.stack([out * gain, right * gain], axis=1)
    stereo = np.clip(stereo, -1.0, 1.0)
    pcm = (stereo * 32767).astype(np.int16)
    path = sys.argv[1] if len(sys.argv) > 1 else "audio.wav"
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"wrote {path}: {DUR:.0f}s stereo 44100Hz, peak {peak:.2f}, gain {gain:.2f}")


if __name__ == "__main__":
    render()
