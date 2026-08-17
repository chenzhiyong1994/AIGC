from __future__ import annotations

import argparse
import json
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from mutagen import File as MutagenFile


MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
PITCH_NAMES = ["C", "C#/Db", "D", "D#/Eb", "E", "F", "F#/Gb", "G", "G#/Ab", "A", "A#/Bb", "B"]


def _safe_float(value: float | np.floating) -> float:
    if np.isnan(value) or np.isinf(value):
        return 0.0
    return round(float(value), 4)


def _describe_energy_curve(rms: np.ndarray) -> dict:
    if rms.size == 0:
        return {"shape": "unknown", "points": []}

    chunks = np.array_split(rms, min(8, len(rms)))
    points = [_safe_float(np.mean(chunk)) for chunk in chunks]
    start = np.mean(points[:2]) if len(points) >= 2 else points[0]
    end = np.mean(points[-2:]) if len(points) >= 2 else points[-1]
    peak_index = int(np.argmax(points))

    if end > start * 1.25:
        shape = "rising"
    elif start > end * 1.25:
        shape = "falling"
    elif peak_index >= max(1, len(points) - 3):
        shape = "late climax"
    elif peak_index <= 2:
        shape = "early peak"
    else:
        shape = "balanced / wave-like"

    return {"shape": shape, "points": points, "peak_index": peak_index}


def _estimate_key(chroma: np.ndarray) -> dict:
    if chroma.size == 0:
        return {"key": "unknown", "confidence": 0.0}

    profile = np.mean(chroma, axis=1)
    if np.allclose(profile.sum(), 0):
        return {"key": "unknown", "confidence": 0.0}

    profile = (profile - profile.mean()) / (profile.std() + 1e-8)
    scores: list[tuple[str, float]] = []
    for i in range(12):
        major = np.roll(MAJOR_PROFILE, i)
        minor = np.roll(MINOR_PROFILE, i)
        major = (major - major.mean()) / major.std()
        minor = (minor - minor.mean()) / minor.std()
        scores.append((f"{PITCH_NAMES[i]} major", float(np.corrcoef(profile, major)[0, 1])))
        scores.append((f"{PITCH_NAMES[i]} minor", float(np.corrcoef(profile, minor)[0, 1])))

    scores.sort(key=lambda item: item[1], reverse=True)
    top, second = scores[0], scores[1]
    return {
        "key": top[0],
        "confidence": _safe_float(max(0.0, top[1] - second[1])),
        "top_candidates": [{"key": k, "score": _safe_float(v)} for k, v in scores[:5]],
    }


def analyze(path: Path) -> dict:
    metadata = MutagenFile(path)
    file_info = {
        "path": str(path),
        "suffix": path.suffix.lower(),
        "size_mb": _safe_float(path.stat().st_size / 1024 / 1024),
    }
    if metadata and metadata.info:
        file_info["metadata_length_sec"] = _safe_float(getattr(metadata.info, "length", 0.0))
        file_info["bitrate"] = int(getattr(metadata.info, "bitrate", 0) or 0)

    y, sr = librosa.load(path, sr=None, mono=True)
    duration = librosa.get_duration(y=y, sr=sr)

    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, units="time")
    rms = librosa.feature.rms(y=y)[0]
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]
    rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)[0]
    contrast = librosa.feature.spectral_contrast(y=y, sr=sr)
    zcr = librosa.feature.zero_crossing_rate(y=y)[0]
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)

    beat_intervals = np.diff(beats) if len(beats) > 1 else np.array([])
    result = {
        "file": file_info,
        "audio": {
            "duration_sec": _safe_float(duration),
            "sample_rate": int(sr),
            "channels_analyzed": "mono mixdown",
        },
        "tempo_and_rhythm": {
            "estimated_bpm": _safe_float(np.asarray(tempo).item() if np.asarray(tempo).size == 1 else np.mean(tempo)),
            "beat_count": int(len(beats)),
            "beat_interval_mean_sec": _safe_float(np.mean(beat_intervals)) if beat_intervals.size else 0.0,
            "onset_count": int(len(onsets)),
            "onset_density_per_sec": _safe_float(len(onsets) / duration) if duration else 0.0,
        },
        "tonal": _estimate_key(chroma),
        "energy_curve": _describe_energy_curve(rms),
        "timbre_spectrum": {
            "rms_mean": _safe_float(np.mean(rms)),
            "rms_std": _safe_float(np.std(rms)),
            "spectral_centroid_mean": _safe_float(np.mean(centroid)),
            "spectral_bandwidth_mean": _safe_float(np.mean(bandwidth)),
            "spectral_rolloff_mean": _safe_float(np.mean(rolloff)),
            "zero_crossing_rate_mean": _safe_float(np.mean(zcr)),
            "spectral_contrast_mean_by_band": [_safe_float(v) for v in np.mean(contrast, axis=1)],
            "mfcc_mean": [_safe_float(v) for v in np.mean(mfcc, axis=1)],
        },
    }

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze an audio reference for AIGC music style translation.")
    parser.add_argument("audio", type=Path, help="Path to an audio file.")
    parser.add_argument("--out", type=Path, help="Optional JSON output path.")
    args = parser.parse_args()

    result = analyze(args.audio)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
