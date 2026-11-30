from __future__ import annotations
from collections.abc import Set
from copy import deepcopy
from dataclasses import dataclass, field, fields
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from pathlib import Path
from hytils import purple, red
import math
import numpy as np
import torch
from typing import Any, Literal, Optional, TYPE_CHECKING
from warnings import warn

from .torch_tensor import np_to_torch_dtype
from .time_conversions import FrameRate

from .vcodec import (
    Ffv1CodecOption,
    PixFmt,
    VideoCodec,
    vcodec_to_extension,
)
from .profiles import (
    VCODEC_PROFILES,
)
from .presets import X26xPreset
from .pxl_fmt import PIXEL_FORMATS
from .color_space import ColorInfo
from .crf import CRF_RANGES, effective_crf
from .utils import pretty

if TYPE_CHECKING:
    from .media_stream import MediaStream


FShape = tuple[int, int, int]


class InputPattern(Enum):
    SMPTEHDBARS = "smptehdbars"
    YUVTESTSRC = "yuvtestsrc"
    COLORCHART = "colorchart"


pretty_pattern_name: dict[InputPattern, str] = {
    InputPattern.SMPTEHDBARS: "smpte",
    InputPattern.YUVTESTSRC: "yuv",
    InputPattern.COLORCHART: "cchart",
}


class FieldOrder(Enum):
    PROGRESSIVE = 'progressive' # Progressive
    TOP_FIELD_FIRST = 'tt'      # Interlaced, top field coded and displayed first
    BOTTOM_FIELD_FIRST = 'bb'   # Interlaced, bottom field coded and displayed first
    TOP_FIELD_BOTTOM = 'tb'     # Interlaced, top coded first, bottom displayed first
    BOTTOM_FIELD_TOP = 'bt'     # Interlaced, bottom coded first, top displayed first



@dataclass(slots=True)
class PipeFormat:
    dtype: torch.dtype
    pix_fmt: Literal['rgb24', 'rgb48le']
    shape: FShape

    @property
    def nbytes(self) -> int:
        if self.pix_fmt in ('rgb24', 'rgb48le'):
            return (
                math.prod(self.shape) * torch.tensor([], dtype=self.dtype).element_size()
            )
        return int(math.prod(self.shape[:2]) * PIXEL_FORMATS[self.pix_fmt]['pipe_bpp'] / 8)



@dataclass(slots=True)
class Device:
    name: str = 'cpu'
    dtype: torch.dtype = torch.float32



@dataclass(slots=True)
class FFmpegResizer:
    enabled: bool = False
    use_sar: bool = True
    algorithm: Literal['lanczos', 'bicubic'] = 'bicubic'
    side: Literal['width', 'height'] = 'width'
    size: tuple[int, int] = (0, 0)



@dataclass(slots=True)
class VideoStreamFormat:
    shape: FShape
    dtype: torch.dtype
    pix_fmt: Literal['rgb'] | None
    frame_count: int

    @property
    def frame_nbytes(self) -> int:
        return math.prod(self.shape) * torch.empty(0, dtype=self.dtype).element_size()



@dataclass
class VideoStream:
    filepath: Path
    codec: VideoCodec

    shape: FShape

    # Raw Frame Rate
    #  how the muxer (container) or codec declares the frame timing,
    #  not necessarily the actual playback rate.
    #  may be inaccurate or higher than real frame rate,
    #  especially in variable frame rate (VFR) videos.
    frame_rate_r: FrameRate

    # Average Frame Rate
    #  computed from the video's total frames and total duration
    #  real playback: how many frames per second are actually shown
    frame_rate_avg: FrameRate

    frame_count: int
    duration: Decimal

    pix_fmt: PixFmt

    is_frame_rate_fixed: bool = True

    sar: Fraction = Fraction(1, 1)
    dar: Fraction = Fraction(1, 1)

    interlaced: bool = False
    field_order: FieldOrder = FieldOrder.PROGRESSIVE

    profile: Optional[str] = ""
    tune: str | None = None

    color: ColorInfo = field(default_factory=ColorInfo)

    metadata: dict[str, str] = None

    resize: FFmpegResizer = field(default_factory=FFmpegResizer)
    device: Device = field(default_factory=Device)
    pipe_format: PipeFormat = field(default=None, repr=False, compare=False)

    parent: Optional[MediaStream] = field(default=None, repr=False, compare=False)


    def __post_init__(self):
        if not isinstance(self, OutVideoStream):
            pipe_pixel_format: PixFmt = PIXEL_FORMATS[self.pix_fmt.value]['pipe_pxl_fmt']
            if pipe_pixel_format in (PixFmt.RGB24, PixFmt.RGBA24):
                pipe_dtype: torch.dtype = torch.uint8
            elif pipe_pixel_format in (PixFmt.RGB48, PixFmt.RGBA48):
                pipe_dtype: torch.dtype = torch.uint16
            else:
                raise NotImplementedError(f"not supported: {pipe_pixel_format}")

            shape = self._calculate_pipe_shape()
            self.pipe_format = PipeFormat(
                dtype=pipe_dtype,
                pix_fmt=pipe_pixel_format.value,
                shape=shape,
                # nbytes=math.prod(shape) * torch.tensor([], dtype=pipe_dtype).element_size(),
                # device='cpu'
            )
        self._codec = self.codec


    def __str__(self) -> str:
        return pretty(self)


    def _calculate_pipe_shape(self) -> FShape:
        h, w, c = self.shape
        if self.resize.use_sar:
            if self.resize.side == 'width':
                w = int(w * self.sar.numerator / self.sar.denominator)
            else:
                h = int(h * self.sar.denominator / self.sar.numerator)
        if self.resize.enabled:
            raise ValueError(red("not yet implemented"))
        return (h, w, c)


    @property
    def height(self) -> int:
        return self.shape[0]


    @property
    def width(self) -> int:
        return self.shape[1]


    @property
    def channels(self) -> int:
        return self.shape[2]


    def set_pipe_dtype(self, dtype: torch.dtype | np.dtype) -> None:
        """Video pipe from/to FFmpeg
        """
        if not isinstance(self, OutVideoStream):
            return
        torch_dtype: torch.dtype = np_to_torch_dtype(dtype)
        self._pipe_format.dtype = torch_dtype
        self._pipe_format.pix_fmt = 'rgb24' if torch_dtype == torch.uint8 else 'rgb48le'
        self._pipe_format.shape = self._calculate_pipe_shape()
        self._pipe_format.nbytes = (
            math.prod(self._pipe_format.shape)
            * torch.tensor([], dtype=torch_dtype).element_size()
        )


    def set_device(
        self,
        device: str,
        dtype: torch.dtype = torch.float32
    ) -> None:
        if device == "cpu":
            dtype = torch.float32
        self.device = Device(name=device, dtype=dtype)


    def stream_format(self) -> VideoStreamFormat | None:
        # The decoder will output frame in this format
        if not isinstance(self, OutVideoStream):
            return VideoStreamFormat(
                shape=self.shape,
                dtype=self.pipe_format.dtype,
                pix_fmt="rgb",
                frame_count=self.parent.seek.count
            )
        return None



@dataclass
class OutVideoStream(VideoStream):
    parent: Optional[MediaStream] = field(default=None, repr=False, compare=False)
    _extra_params: list[str] = field(default_factory=list)
    _crf: int | None  = None
    _profile: str = ""
    codec_options: Ffv1CodecOption | None = None
    add_prop_suffix: bool = False
    _preset: X26xPreset | None = None
    # Input stream format
    _stream_format: VideoStreamFormat = field(default=None, repr=False, compare=False)
    # FFmpeg pipe format: the encoder thread is in charge of converting
    #   from input stream format to this pipe format
    _pipe_format: PipeFormat = field(default=None, repr=False, compare=False)
    # Used to generate a video from pattern
    _from_pattern: InputPattern = field(default=None, repr=False, compare=False)


    def __post_init__(self):
        super().__post_init__()
        self._codec: VideoCodec = self.codec
        # self.set_pipe_format(dtype=self.dtype)


    @property
    def input_stream_format(self) -> VideoStreamFormat:
        return self._stream_format


    @input_stream_format.setter
    def input_stream_format(self, stream_format: VideoStreamFormat) -> None:
        self._stream_format = stream_format
        # Update FFmpeg pipe shape
        self.pipe_format.shape = stream_format.shape


    @property
    def codec(self) -> VideoCodec:
        return self._codec


    @codec.setter
    def codec(self, codec: VideoCodec) -> None:
        self._codec = codec
        fp = self.filepath
        if fp:
            directory, basename = fp.parent, fp.name
            self.filepath = directory / f"{basename}{vcodec_to_extension[codec]}"
            if self.parent is not None:
                self.parent.filepath = self.filepath


    @property
    def extra_params(self) -> list[str]:
        return self._extra_params


    @extra_params.setter
    def extra_params(self, params: str | list[str]) -> None:
        if isinstance(params, str):
            self._extra_params = [x for x in params.split(" ") if x]
        elif isinstance(params, list | tuple):
            self._extra_params = [x for x in params if x]
        else:
            raise TypeError(f"Wrong type: {type(params)}")


    @property
    def frame_rate(self) -> Fraction:
        return self.frame_rate_avg


    @frame_rate.setter
    def frame_rate(self, value: FrameRate | int | float, variable: bool = False) -> None:
        if variable:
            raise NotImplementedError(f"Variable frame rate is not yet available")

        self.is_frame_rate_fixed = True

        if isinstance(value, Fraction):
            self.frame_rate_avg = value

        elif isinstance(value, int):
            self.frame_rate_avg = Fraction(value, 1)

        elif isinstance(value, float):
            if value % 29.97 == 0:
                self.frame_rate_avg = Fraction(int(value / 29.97) * 30000, 1001)
            elif value % 23.976 == 0:
                self.frame_rate_avg = Fraction(int(value / 23.976) * 24000, 1001)
            else:
                raise NotImplementedError(f"{value} is not a valid frame rate")

        else:
            raise ValueError(f"{type[value]} is not a valid type for frame_rate")


    @property
    def preset(self) -> X26xPreset:
        return self._preset


    @preset.setter
    def preset(self, preset: X26xPreset) -> None:
        if preset in X26xPreset:
            self._preset = preset


    @property
    def crf(self) -> int | None:
        # libx264	    0–51	(23)
        # libx265	    0–51	(28)
        # libvpx-vp9	0–63	(31)
        if self.codec not in CRF_RANGES:
            return None
        self._crf


    @crf.setter
    def crf(self, crf: int) -> None:
        self._crf = effective_crf(crf=crf)


    @property
    def profile(self) -> str:
        if self._profile:
            if self._profile in VCODEC_PROFILES[self._codec]:
                return self._profile
            else:
                raise ValueError(f"\'{self._profile}\' is not a valid profile for {self._codec}, available: {VCODEC_PROFILES[self._codec]}")
        return ""


    @profile.setter
    def profile(self, profile: str) -> None:
        if profile and profile not in VCODEC_PROFILES[self._codec]:
            raise ValueError(f"\'{profile}\' is not a valid profile for {self._codec}, available: {VCODEC_PROFILES[self._codec]}")
        self._profile = profile


    @classmethod
    def from_video_stream(cls, vs: VideoStream) -> "OutVideoStream":
        skip = {"filepath", "parent", "profile"}
        kwargs = {
            f.name: deepcopy(getattr(vs, f.name))
            for f in fields(VideoStream)
            if f.name not in skip
        }

        is_out = isinstance(vs, OutVideoStream)
        if is_out:
            kwargs.update(
                _extra_params=list(vs._extra_params),
                _crf=vs._crf,
                _profile=vs._profile,
                codec_options=deepcopy(vs.codec_options),
                _preset=vs._preset,
                resize=FFmpegResizer(enabled=False)
            )
        else:
            # Profil du fichier source : conservé s'il est valide pour le codec
            # (le codec est repris tel quel de la source).
            src = (vs.profile or "").strip().lower().replace(" ", "_")
            kwargs["_profile"] = src if src in VCODEC_PROFILES.get(vs.codec, ()) else ""

        new = cls(filepath=None, parent=None, **kwargs)
        if is_out:
            new._pipe_format = deepcopy(vs._pipe_format)

        return new


    @property
    def from_pattern(self) -> InputPattern:
        return self._from_pattern

    @from_pattern.setter
    def from_pattern(self, pattern: InputPattern) -> None:
        self._from_pattern = pattern
