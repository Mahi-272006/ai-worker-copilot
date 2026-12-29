
import array
import math
import shutil
import subprocess
import webrtcvad

from pathlib import Path


SAMPLE_RATE = 16000
FRAME_DURATION_MS = 30
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_DURATION_MS / 1000)
FRAME_BYTES = FRAME_SAMPLES * 2

MIN_DURATION_SECONDS = 0.5
MAX_DURATION_SECONDS = 300

MIN_SPEECH_RMS_DBFS = -55

# Initial thresholds; calibrate with real recordings.
SILENCE_THRESHOLD_DBFS = -60
MIN_BACKGROUND_FRAMES = 10

LOW_SNR_DB = 5
WARNING_SNR_DB = 10

VAD_AGGRESSIVENESS = 2


def calculate_rms(samples):
    """Calculate RMS loudness from audio samples."""

    if len(samples) == 0:
        return 0

    sum_of_squares = sum(
        (sample / 32768) ** 2 for sample in samples
    )

    return math.sqrt(sum_of_squares / len(samples))


def to_dbfs(value):
    """Convert normalized audio level into dBFS."""

    if value <= 0:
        return -100.0

    return 20 * math.log10(value)


def calculate_median(values):
    """Calculate median without requiring another library."""

    if not values:
        return None

    sorted_values = sorted(values)
    middle = len(sorted_values) // 2

    if len(sorted_values) % 2 == 0:
        return (
            sorted_values[middle - 1] + sorted_values[middle]
        ) / 2

    return sorted_values[middle]


def check_audio_quality(audio_path: str) -> dict:
    """
    Analyse recording quality, speech activity,
    silence and estimated background noise.

    Original audio is never modified.
    """

    path = Path(audio_path)

    if not path.exists() or not path.is_file():
        return {
            "status": "failed",
            "usable": False,
            "error": "Audio file not found or invalid.",
        }

    if shutil.which("ffmpeg") is None:
        return {
            "status": "failed",
            "usable": False,
            "error": "FFmpeg is not available in PATH.",
        }

    try:
        # Decode audio into 16 kHz, mono, 16-bit PCM.
        result = subprocess.run(
            [
                "ffmpeg",
                "-v", "error",
                "-i", str(path),
                "-f", "s16le",
                "-acodec", "pcm_s16le",
                "-ac", "1",
                "-ar", str(SAMPLE_RATE),
                "pipe:1",
            ],
            capture_output=True,
            check=True,
            timeout=60,
        )

        raw_audio = result.stdout

        samples = array.array("h")
        samples.frombytes(raw_audio)

        if not samples:
            return {
                "status": "failed",
                "usable": False,
                "error": "No audio samples could be decoded.",
            }

        # 1. Overall audio measurements.
        duration = len(samples) / SAMPLE_RATE

        overall_rms = calculate_rms(samples)
        overall_rms_dbfs = to_dbfs(overall_rms)

        peak_level = max(
            abs(sample) for sample in samples
        ) / 32768

        clipped_samples = sum(
            1 for sample in samples
            if abs(sample) / 32768 >= 0.99
        )

        clipping_ratio = clipped_samples / len(samples)

        # 2. Prepare speech detection.
        vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)

        speech_rms_values = []
        background_rms_values = []

        speech_frames = 0
        silence_frames = 0
        background_frames = 0

        total_frames = len(raw_audio) // FRAME_BYTES

        # 3. Analyse each 30 ms audio frame.
        for i in range(total_frames):

            start = i * FRAME_BYTES
            end = start + FRAME_BYTES

            frame = raw_audio[start:end]

            frame_samples = array.array("h")
            frame_samples.frombytes(frame)

            frame_rms = calculate_rms(frame_samples)
            frame_dbfs = to_dbfs(frame_rms)

            is_speech = vad.is_speech(
                frame,
                SAMPLE_RATE
            )

            if is_speech:
                speech_frames += 1
                speech_rms_values.append(frame_rms)

            else:
                # Non-speech does not automatically mean noise.
                # Very quiet frames are classified separately.
                if frame_dbfs <= SILENCE_THRESHOLD_DBFS:
                    silence_frames += 1

                else:
                    background_frames += 1
                    background_rms_values.append(frame_rms)

        # 4. Calculate durations.
        speech_duration = (
            speech_frames * FRAME_DURATION_MS / 1000
        )

        silence_duration = (
            silence_frames * FRAME_DURATION_MS / 1000
        )

        background_duration = (
            background_frames * FRAME_DURATION_MS / 1000
        )

        speech_ratio = (
            speech_frames / total_frames
            if total_frames else 0
        )

        # 5. Calculate speech loudness.
        speech_rms = (
            math.sqrt(
                sum(value ** 2 for value in speech_rms_values)
                / len(speech_rms_values)
            )
            if speech_rms_values else 0
        )

        speech_rms_dbfs = to_dbfs(speech_rms)

        # 6. Estimate background noise.
        # Use the median frame RMS to reduce the effect
        # of occasional loud non-speech sounds.
        noise_rms = None
        noise_rms_dbfs = None
        estimated_snr_db = None

        background_status = "insufficient_data"

        if len(background_rms_values) >= MIN_BACKGROUND_FRAMES:

            noise_rms = calculate_median(
                background_rms_values
            )

            if noise_rms is not None and noise_rms > 0:

                noise_rms_dbfs = to_dbfs(noise_rms)

                if speech_rms > 0:
                    estimated_snr_db = round(
                        20 * math.log10(
                            speech_rms / noise_rms
                        ),
                        2,
                    )

                background_status = "estimated"

        # 7. Assess recording quality.
        warnings = []

        if duration < MIN_DURATION_SECONDS:
            warnings.append("Recording is too short.")

        if duration > MAX_DURATION_SECONDS:
            warnings.append("Recording exceeds the duration limit.")

        if speech_frames == 0:
            warnings.append("No likely speech detected.")

        if speech_frames > 0 and speech_rms_dbfs < MIN_SPEECH_RMS_DBFS:
            warnings.append("Detected speech is extremely quiet.")

        if clipping_ratio > 0.01:
            warnings.append("Audio may be distorted due to clipping.")

        if background_status == "insufficient_data":

            warnings.append(
                "Not enough audible non-speech audio to estimate background noise."
            )

        elif estimated_snr_db is not None:

            if estimated_snr_db < LOW_SNR_DB:
                warnings.append(
                    "Possible significant background noise."
                )

            elif estimated_snr_db < WARNING_SNR_DB:
                warnings.append(
                    "Background noise may affect transcription."
                )

        # Low SNR alone does not automatically reject audio.
        usable = (
            MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS
            and speech_frames > 0
            and speech_rms_dbfs >= MIN_SPEECH_RMS_DBFS
        )

        if not usable:
            quality_status = "unusable"

        elif warnings:
            quality_status = "usable_with_warnings"

        else:
            quality_status = "usable"

        return {
            "status": "success",
            "usable": usable,
            "quality_status": quality_status,

            "duration_seconds": round(duration, 2),

            "overall_rms_dbfs": round(
                overall_rms_dbfs, 2
            ),

            "speech_rms_dbfs": round(
                speech_rms_dbfs, 2
            ),

            "peak_level": round(peak_level, 4),
            "clipping_ratio": round(clipping_ratio, 4),

            "speech_duration_seconds": round(
                speech_duration, 2
            ),

            "silence_duration_seconds": round(
                silence_duration, 2
            ),

            "background_duration_seconds": round(
                background_duration, 2
            ),

            "speech_ratio": round(speech_ratio, 3),

            "background_status": background_status,

            "estimated_noise_dbfs": (
                round(noise_rms_dbfs, 2)
                if noise_rms_dbfs is not None else None
            ),

            "estimated_snr_db": estimated_snr_db,

            "warnings": warnings,
        }

    except subprocess.TimeoutExpired:
        return {
            "status": "failed",
            "usable": False,
            "error": "Audio quality check timed out.",
        }

    except subprocess.CalledProcessError:
        return {
            "status": "failed",
            "usable": False,
            "error": "Unable to decode the audio file.",
        }

    except Exception as exc:
        return {
            "status": "failed",
            "usable": False,
            "error": f"Audio quality check failed: {str(exc)}",
        }
