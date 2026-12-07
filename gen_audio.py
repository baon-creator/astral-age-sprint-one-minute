#!/usr/bin/env python3
"""Original synth-pad score for Astral Age Sprint (60 s, stereo 44.1 kHz).

All synthesis, no samples: detuned sine pads (slow attack/release) over a
four-chord 80s New Age progression, plus a soft pentatonic pluck arpeggio
and a high shimmer. Written as 16-bit PCM WAV with the stdlib `wave` module.
"""
import math
import os
import wave

import numpy as np

SR = 44100
DUR = 60.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio.wav")

# Am9 -> Fmaj7 -> Cmaj7 -> Em7, 15 s each (frequencies in Hz)
CHORDS = [
    [110.00, 130.81, 164.81, 196.00, 246.94],   # A2 C3 E3 G3 B3  (Am9)
    [87.31, 130.81, 164.81, 174.61, 220.00],    # F2 C3 E3 F3 A3  (Fmaj7)
    [130.81, 164.81, 196.00, 246.94, 293.66],   # C3 E3 G3 B3 D4  (Cmaj7)
    [82.41, 123.47, 164.81, 196.00, 246.94],    # E2 B2 E3 G3 B3  (Em7)
]
# pentatonic pluck notes (A minor pentatonic, two octaves)
PENTA = [220.00, 261.63, 293.66, 329.63, 392.00,
         440.00, 523.25, 587.33, 659.25, 783.99]


def pad_chord(freqs, n, t0):
    """Detuned sine pad with slow attack and release, gentle LFO shimmer."""
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for f in freqs:
        for det in (-0.997, 1.0, 1.004):
            sig += np.sin(2 * np.pi * f * det * t + 0.7 * f)
        sig += 0.35 * np.sin(2 * np.pi * f * 2 * t)   # soft 2nd harmonic
    # envelope: 3 s attack, 3 s release
    env = np.ones(n)
    a = int(3 * SR)
    r = int(3 * SR)
    env[:a] = np.linspace(0, 1, a) ** 2
    env[-r:] = np.linspace(1, 0, r) ** 2
    # slow breathing LFO
    env *= 0.9 + 0.1 * np.sin(2 * np.pi * 0.08 * (t + t0))
    return sig * env / (len(freqs) * 3.2)


def pluck(freq, n, start, dur=1.6):
    """Soft sine pluck with exponential decay."""
    m = int(dur * SR)
    if start + m > n:
        m = n - start
    if m <= 0:
        return None, 0
    t = np.arange(m) / SR
    env = np.exp(-3.2 * t / dur)
    sig = (np.sin(2 * np.pi * freq * t)
           + 0.4 * np.sin(2 * np.pi * freq * 2 * t)) * env
    return sig, start


def main():
    n = int(DUR * SR)
    mix = np.zeros(n)
    # pads: one chord per 15 s, crossfaded 1 s at the joins
    chord_len = int(15 * SR)
    for i, freqs in enumerate(CHORDS):
        start = i * chord_len
        seg = pad_chord(freqs, chord_len + SR, i * 15)
        end = min(n, start + len(seg))
        mix[start:end] += seg[:end - start] * 0.5
    # arpeggio: a pluck every 0.5 s, walking the pentatonic scale
    step = 0
    for k in range(int(DUR / 0.5)):
        start = int(k * 0.5 * SR)
        # gentle melodic contour: up 4, down 2, repeat
        idx = (step % 8)
        freq = PENTA[idx]
        step += 1 if (k % 6) < 4 else -1
        step = max(0, min(len(PENTA) - 1, step))
        sig, s = pluck(freq, n, start)
        if sig is not None:
            mix[s:s + len(sig)] += sig * 0.22
    # high shimmer: very soft slow sine cluster, fades in after 30 s
    t = np.arange(n) / SR
    shim = (np.sin(2 * np.pi * 1046.5 * t) + np.sin(2 * np.pi * 1318.5 * t)) * 0.5
    fade = np.clip((t - 30) / 10, 0, 1) * np.clip((60 - t) / 5, 0, 1)
    mix += shim * fade * 0.05
    # stereo: slight delay/width via phase-shifted copy
    left = mix * 0.9
    right = np.roll(mix, int(0.004 * SR)) * 0.9
    # normalise to -3 dBFS peak
    peak = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-9)
    scale = (10 ** (-3 / 20)) / peak
    stereo = np.stack([left * scale, right * scale], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(OUT, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
