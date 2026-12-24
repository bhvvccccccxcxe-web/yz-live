#!/usr/bin/env bash
# Rain bed, synthesised here: no downloaded audio, nothing that belongs to anyone else.
# Two decorrelated pink-noise channels, band-limited to the rain band and slowed by a
# gentle tremolo so it breathes instead of hissing. Mixed low on purpose: this is a
# background bed for studying, not a track.
set -euo pipefail
OUT="${1:-audio/rain.flac}"
DUR="${2:-3600}"
mkdir -p "$(dirname "$OUT")"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "anoisesrc=color=pink:amplitude=0.22:duration=${DUR}:sample_rate=48000" \
  -f lavfi -i "anoisesrc=color=pink:amplitude=0.22:duration=${DUR}:sample_rate=48000" \
  -filter_complex "[0:a]highpass=f=600,lowpass=f=7000,tremolo=f=0.1:d=0.25[a0];[1:a]highpass=f=600,lowpass=f=7000,tremolo=f=0.13:d=0.2[a1];[a0][a1]amerge=inputs=2,volume=1.5,alimiter=limit=0.7[a]" \
  -map "[a]" -c:a flac "$OUT"
ls -l "$OUT"
