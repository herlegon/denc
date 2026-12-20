import numpy as np


def np_to_float32(img: np.ndarray) -> np.ndarray:
    """Convert a np array from uint8 to float
        without normalizing it
    """
    if img.dtype == np.float32:
        return img
    div = float(np.iinfo(img.dtype).max)
    img = img.astype(np.float32)
    img /= div
    return img



def np_to_float16(img: np.ndarray) -> np.ndarray:
    """Convert a np array from uint8 to float
        without normalizing it
    """
    if img.dtype == np.float16:
        return img
    div = float(np.iinfo(img.dtype).max)
    img = img.astype(np.float16)
    img /= div
    return img



def np_to_uint8(img: np.ndarray) -> np.ndarray:
    """Convert an array to uint8 (no normalization).

    float32/float64: values in [0, 1] -> [0, 255], rounded and saturated
    (out-of-range values are clipped, they never wrap around).
    uint16: [0, 65535] -> [0, 255], rounded.
    """
    if img.dtype == np.uint8:
        return img

    if img.dtype in (np.float32, np.float64):
        out = img * np.float32(255.0)   # single allocation
        out += 0.5                      # round instead of truncate
        np.clip(out, 0.0, 255.0, out=out)
        return out.astype(np.uint8)

    if img.dtype == np.uint16:
        # uint32 to avoid overflow when adding 128; 65535 -> 255
        return ((img.astype(np.uint32) + 128) // 257).astype(np.uint8)

    raise NotImplementedError(f"Cannot convert {img.dtype} np.array to uint8")



def np_to_uint16(img: np.ndarray) -> np.ndarray:
    """Convert an array to uint16 (no normalization).

    float32/float64: values in [0, 1] -> [0, 65535], rounded and saturated
    (out-of-range values are clipped, they never wrap around).
    uint8: [0, 255] -> [0, 65535] (x * 257, exact: 255 -> 65535).
    """
    if img.dtype == np.uint16:
        return img

    if img.dtype in (np.float32, np.float64):
        out = img * np.float32(65535.0)
        out += 0.5
        np.clip(out, 0.0, 65535.0, out=out)
        return out.astype(np.uint16)

    if img.dtype == np.uint8:
        # cast first: `uint8_array * 257` overflows with NumPy >= 2
        return img.astype(np.uint16) * np.uint16(257)

    raise NotImplementedError(f"Cannot convert {img.dtype} np.array to uint16")


