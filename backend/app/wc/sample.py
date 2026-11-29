from __future__ import annotations

from typing import Any
from pathlib import Path

AUDIO_DIR = Path(__file__).resolve().parent / "sample_audio"

SAMPLE: dict[str, Any] = {
    "title": 'How heat pumps work',
    "key_points": [
        'A heat pump moves existing heat instead of creating it | wrong: creates heat, create heat, makes heat',
        'It uses electricity to run the compressor',
        'It can take heat from outdoor air even in cold weather | wrong: only works if the air is warm',
    ],
    "transcripts": [
        'A heat pump moves existing heat instead of creating it. It uses electricity to run a compressor, and it can take heat from outdoor air even in cold weather.',
        'A heat pump moves existing heat from outdoors to inside instead of making new heat. It uses electricity for the compressor, and it can still take heat from outdoor air even in cold weather.',
        'A heat pump creates heat inside using electricity. It runs a compressor and works in cold air.',
        'The pump only works if the air is warm, and it creates heat.',
    ],
    "audio": lambda i: (AUDIO_DIR / f"voice{i}.wav").read_bytes(),
}
