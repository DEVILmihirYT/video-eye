"""video-eye: clip any video into frames for any AI model -- no AI in the clipping.

Default (``mode="fixed"``): one frame every 0.1s (10 fps), uniformly, regardless
of movement -- pure ffmpeg. The model prompt states exactly how many frames
were clipped and at what rate. ``video-eye clip`` also writes ``ai_context.txt``
so any external AI can read the same explanation next to the frames.

Optional ``mode="motion"``: a new segment starts the moment anything moves in
the scene (even a 1-inch hand movement at ``ultra`` sensitivity).
"""
from .analyze import AnalysisResult, analyze_video
from .config import Config
from .segment import PRESETS, Segment, SegParams, segment_video, segments_from_scores

__version__ = "0.1.2"
__all__ = [
    "analyze_video", "AnalysisResult", "Config",
    "segment_video", "segments_from_scores", "Segment", "SegParams", "PRESETS",
]
