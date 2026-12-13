from datetime import (
    datetime,
    timedelta,
)
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import math
from typing import TypeAlias


FrameRate: TypeAlias = Fraction


def frame_rate_to_str(frame_rate: FrameRate) -> str:
    if (
        isinstance(frame_rate, int)
        or isinstance(frame_rate, float) and int(frame_rate) == frame_rate
    ):
        return f"{int(frame_rate)}"

    return (
        f"{frame_rate.numerator/frame_rate.numerator:.02f}"
        if frame_rate.denominator > 1
        else f"{frame_rate.numerator}"
    )


def frame_to_s(no: int, frame_rate: FrameRate) -> float:
    return float(no * frame_rate.denominator) / float(frame_rate.numerator)


def frame_to_ms(no: int, frame_rate: FrameRate) -> float:
    return 1000. * frame_to_s(no, frame_rate)


def frame_to_sexagesimal(no: int, frame_rate: FrameRate) -> str:
    """This function returns an approximate segaxesimal value.
        the ms are rounded to the near integer value.
        FFmpeg '-ss' option uses rounded ms
    """
    s: float = (float(no * frame_rate.denominator)) / float(frame_rate.numerator)
    frac, s = math.modf(s)
    return f"{timedelta(seconds=int(s))}.{int(1000 * frac):03}"


def ms_to_frame(ms: float, frame_rate: FrameRate) -> int:
    return round((ms * frame_rate.numerator) / (1000. * frame_rate.denominator))


def sexagesimal_to_frame(hms: str, frame_rate: FrameRate) -> int:
    h_m_s = hms.strip().split(':')
    h_m_s_len: int = len(h_m_s)
    if not hms.strip() or not 1 <= h_m_s_len <= 3:
        raise ValueError(f"[{hms}] is not valid sexagesimal value")
    try:
        s = Decimal(h_m_s[-1])
        m = Decimal(h_m_s[-2]) if h_m_s_len > 1 else Decimal(0)
        h = Decimal(h_m_s[-3]) if h_m_s_len > 2 else Decimal(0)
    except InvalidOperation as e:
        raise ValueError(f"[{hms}] is not valid sexagesimal value") from e
    if h < 0 or m < 0 or s < 0:
        raise ValueError(f"Negative sexagesimal value is not allowed: [{hms}]")
    total_s = h * 3600 + m * 60 + s
    return round(total_s * Decimal(frame_rate.numerator) / Decimal(frame_rate.denominator))


def s_to_sexagesimal(s: float) -> str:
    frac, s = math.modf(s)
    return f"{timedelta(seconds=int(s))}.{int(1000 * frac):03}"


def current_datetime_str() -> str:
    return datetime.now().strftime(r"%Y-%m-%d %H:%M:%S")


def reformat_datetime(date_str: str) -> str | None:
    """Returns the datetime to a string which can be used as a filename"""
    date_format = "%a, %d %b %Y %H:%M:%S GMT"
    try:
        d = datetime.strptime(date_str, date_format)
    except:
        d_str: str = date_str
        for c in (' ', ',', ':', ','):
            d_str = d_str.replace(c, '_')
        return d_str
    return d.strftime("%Y-%m-%d_%H-%M-%S")
