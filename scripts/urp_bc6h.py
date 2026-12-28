"""Unsigned BC6H (UF16) encoder for smooth HDR images, using the one-region 10-bit mode only.

Lightmaps are low-frequency, so one mode is enough and the block size stays at 16 bytes.
Decoding uses imagecodecs. All math runs on half-float bit patterns, as the format does.
"""
import imagecodecs
import numpy

BLOCK_BYTES = 16
MODE = 0x03
ENDPOINT_BITS = 10
ENDPOINT_MAX = (1 << ENDPOINT_BITS) - 1
HALF_MAX = 0x7BFF
HALF_LIMIT = 65504.0
WEIGHTS = numpy.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64])


def decode(data, width, height):
    """Return float16 RGB pixels of one mip; sizes below 4 are cropped from their block."""
    padded = (-(-height // 4) * 4, -(-width // 4) * 4, 3)
    return imagecodecs.bcn_decode(data, 6, shape=padded)[:height, :width]


def _blocks(pixels):
    height, width = pixels.shape[:2]
    pixels = numpy.pad(pixels, ((0, -height % 4), (0, -width % 4), (0, 0)), mode='edge')
    rows, columns = pixels.shape[0] // 4, pixels.shape[1] // 4
    return pixels.reshape(rows, 4, columns, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3)


def _fit(values):
    """Return the two endpoints of the principal axis of each block."""
    mean = values.mean(1, keepdims=True)
    centered = values - mean
    axis = centered.max(1) - centered.min(1) + 1e-3
    covariance = numpy.einsum('nij,nik->njk', centered, centered)
    for _ in range(4):
        axis = numpy.einsum('njk,nk->nj', covariance, axis) + 1e-6
        axis /= numpy.linalg.norm(axis, axis=1, keepdims=True)
    position = numpy.einsum('nij,nj->ni', centered, axis)
    low, high = position.min(1)[:, None], position.max(1)[:, None]
    return mean[:, 0] + low * axis, mean[:, 0] + high * axis


def _quantize(endpoint):
    """Map half bits to 10-bit endpoints, inverting the unquantize and the final 31/64 scale."""
    return numpy.clip(numpy.rint((endpoint * 64 / 31 - 32) / 64), 0, ENDPOINT_MAX).astype('i8')


def _unquantize(value):
    full = ((value << 16) + 0x8000) >> ENDPOINT_BITS
    return numpy.where(value == 0, 0, numpy.where(value == ENDPOINT_MAX, 0xFFFF, full))


def _select(values, first, second):
    first, second = _unquantize(first)[:, None], _unquantize(second)[:, None]
    weights = WEIGHTS[None, :, None]
    palette = (((first * (64 - weights) + second * weights + 32) >> 6) * 31) >> 6
    error = ((values[:, :, None] - palette[:, None]) ** 2).sum(-1)
    return error.argmin(-1)


def _pack(first, second, index):
    # The first index stores 3 bits, so its top bit must be 0: swap the endpoints otherwise.
    swap = index[:, 0] >= 8
    first, second = numpy.where(swap[:, None], second, first), numpy.where(swap[:, None], first, second)
    index = numpy.where(swap[:, None], 15 - index, index).astype('u8')
    fields = [first[:, 0], first[:, 1], first[:, 2], second[:, 0], second[:, 1], second[:, 2]]
    low = numpy.full(len(first), MODE, 'u8')
    for number, field in enumerate(fields[:5]):
        low |= field.astype('u8') << numpy.uint64(5 + number * ENDPOINT_BITS)
    low |= fields[5].astype('u8') << numpy.uint64(55)
    high = fields[5].astype('u8') >> numpy.uint64(9)
    high |= index[:, 0] << numpy.uint64(1)
    for number in range(1, 16):
        high |= index[:, number] << numpy.uint64(number * 4)
    return numpy.stack([low, high], 1).astype('<u8').tobytes()


def encode(pixels, batch=65536):
    """Encode float RGB pixels; negative values become 0 and overflow is limited to the half range."""
    halves = numpy.clip(pixels, 0, HALF_LIMIT).astype('f2').view('u2')
    blocks, output = _blocks(halves).astype('i8'), []
    for start in range(0, len(blocks), batch):
        values = blocks[start:start + batch]
        first, second = (_quantize(numpy.clip(end, 0, HALF_MAX)) for end in _fit(values.astype('f8')))
        output.append(_pack(first, second, _select(values, first, second)))
    return b''.join(output)
