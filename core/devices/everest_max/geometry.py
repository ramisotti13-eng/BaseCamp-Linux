"""Where each Everest Max key is on the keyboard, as plain numbers.

Taken from layout.build_layout: x is the key's centre over the full width
(main block plus numpad), y is 0 for the bottom row and 1 for the top row (F
row). rows() numbers the six key rows from the bottom, 0..5. Keys without an
LED index are left out. Without the numpad module (`numpad=False`) the numpad
keys are left out and x runs over the main block only. Stdlib only; used by the music effects.
"""
from . import layout

_cache = {}


def _compute(shape, numpad=True):
    keys = [k for k in layout.build_layout(shape) if k[1] is not None
            and (numpad or k[2] < layout._NP_X)]
    left = min(k[2] for k in keys)
    right = max(k[2] + k[4] for k in keys)
    cys = {k[1]: k[3] + k[5] / 2.0 for k in keys}
    # Rows come from the normal-height keys (their centre y values); a tall
    # key (numpad Enter, +) takes the row nearest to its own centre.
    kh = min(k[5] for k in keys)
    centres = sorted(set(k[3] + k[5] / 2.0 for k in keys if k[5] == kh))
    rows_c = [[centres[0]]]
    for y in centres[1:]:
        if y - rows_c[-1][-1] > kh / 2.0:
            rows_c.append([y])
        else:
            rows_c[-1].append(y)
    means = [sum(g) / len(g) for g in rows_c]
    n = len(means)
    row_of_y = {}
    for y in set(cys.values()):
        i = min(range(n), key=lambda j: abs(means[j] - y))
        row_of_y[y] = n - 1 - i
    top = min(cys.values())
    bottom = max(cys.values())
    span = (bottom - top) or 1.0
    pts, rows = {}, {}
    for k in keys:
        idx = k[1]
        pts[idx] = ((k[2] + k[4] / 2.0 - left) / float(right - left),
                    (bottom - cys[idx]) / span)
        rows[idx] = row_of_y[cys[idx]]
    return pts, rows


def _get(shape, numpad=True):
    key = (shape, bool(numpad))
    if key not in _cache:
        _cache[key] = _compute(shape, bool(numpad))
    return _cache[key]


def points(shape="ansi", numpad=True):
    """LED index -> (x, y), both 0..1."""
    return _get(shape, numpad)[0]


def row_of(shape="ansi", numpad=True):
    """LED index -> row from the bottom, 0..5."""
    return _get(shape, numpad)[1]
