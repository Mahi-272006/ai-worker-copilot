"""Local synthetic media measurements. No database or external AI calls."""
import io
import json
import math
import shutil
import struct
import tempfile
import time
import wave
from pathlib import Path

import pymupdf
from PIL import Image

from benchmarks.phase8_step5 import working_set_mib
from app.tools.check_audio_quality import check_audio_quality
from app.tools.process_document import process_document
from app.tools.process_image import process_image


def measure(name, path, operation):
    start = time.perf_counter()
    result = operation(str(path))
    elapsed = (time.perf_counter() - start) * 1000
    print(json.dumps({"case": name, "input_bytes": path.stat().st_size,
        "elapsed_ms": round(elapsed, 1), "status": result.get("status"),
        "usable": result.get("usable"), "pages": result.get("page_count"),
        "process_working_set_mib": working_set_mib()}), flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="worker-media-bench-") as folder:
        root = Path(folder)
        image = root / "image.jpg"
        Image.new("RGB", (4000, 3000), (100, 130, 160)).save(image, quality=95)
        measure("image_12mp", image, process_image)
        corrupt = root / "broken.jpg"
        corrupt.write_bytes(b"not an image")
        measure("corrupt_image", corrupt, process_image)
        pdf = root / "pages.pdf"
        with pymupdf.open() as document:
            for i in range(12):
                page = document.new_page()
                if i < 8:
                    page.insert_text((72, 72), f"Inspection record page {i + 1}: synthetic sample text.")
            document.save(pdf)
        measure("pdf_8_text_4_blank_scan_candidates", pdf, process_document)
        if shutil.which("ffmpeg"):
            for seconds in (3, 301):
                audio = root / f"audio-{seconds}.wav"
                rate = 16000
                frame = b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * 220 * n / rate)))
                                 for n in range(rate))
                with wave.open(str(audio), "wb") as output:
                    output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
                    for _ in range(seconds):
                        output.writeframesraw(frame)
                measure(f"audio_{seconds}s", audio, check_audio_quality)
        else:
            print(json.dumps({"case": "audio", "skipped": "ffmpeg unavailable"}))
        print(json.dumps({"temporary_bytes_before_cleanup": sum(p.stat().st_size for p in root.iterdir())}))


if __name__ == "__main__":
    main()
