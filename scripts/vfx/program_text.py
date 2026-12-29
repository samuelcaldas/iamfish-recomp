"""Shorten the recovered GLSL of a VFX program: drop bit casts, name the parameters, and write RANDOM for each draw.

Used by extract_programs.py. The result is for reading, not for compiling.
"""
import re

CASTS = re.compile(r'\b(?:floatBitsToInt|floatBitsToUint|intBitsToFloat|uintBitsToFloat|int|uint)\(')
DRAW = re.compile(
    r'(?m)^\s*(r\d+\.\w) = [^\n]*?1664525 \* [^\n]*\n'
    r'\s*(r\d+\.\w) = \1 >> 9u;\n\s*\2 = \2 \+ 1065353216;\n\s*\2 \+= \(-1\.0\);\n')
CONSTANT = re.compile(r'cb0_0\._m0\[(\d+)u\]\.([xyzw]+)')
LONG_NUMBER = re.compile(r'-?\d+\.\d{5,}(?:e[-+]?\d+)?')


def drop_calls(text):
    """Remove cast calls but keep their argument, minding nested brackets."""
    match = CASTS.search(text)
    while match:
        depth, end = 1, match.end()
        while depth:
            depth += {'(': 1, ')': -1}.get(text[end], 0)
            end += 1
        inner = text[match.end():end - 1]
        simple = re.fullmatch(r'[\w.\[\]]+', inner)
        text = text[:match.start()] + (inner if simple else f'({inner})') + text[end:]
        match = CASTS.search(text, match.start())
    return text


def parameter_names(constant_buffers):
    """Map (register, component) to the name of the parameter stored there."""
    names = {}
    for buffer in constant_buffers:
        if buffer['name'] != 'parameters':
            continue
        for item in buffer['params']:
            width = max(1, item['colCount']) * max(1, item['rowCount'])
            for step in range(width):
                word = item['offset'] // 4 + step
                names[word // 4, 'xyzw'[word % 4]] = item['name'] + ('' if width == 1 else f'.{"xyzw"[step % 4]}')
    return names


def readable(glsl, constant_buffers):
    names = parameter_names(constant_buffers)
    body = drop_calls(glsl[glsl.index('void main()'):])
    body = re.sub(r'(?m)^(\s*r\d+\.\w = )\((.*)\);$', r'\1\2;', body)
    body = DRAW.sub(lambda match: f'    {match[2]} = RANDOM;\n', body)
    body = CONSTANT.sub(lambda match: '{' + ','.join(
        names.get((int(match[1]), part), f'?{match[1]}{part}') for part in match[2]) + '}', body)
    return LONG_NUMBER.sub(lambda match: f'{float(match[0]):.4g}', body)
