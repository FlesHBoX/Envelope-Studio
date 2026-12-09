"""Landscape envelope presets; dimensions in inches, metric sizes converted exactly."""
ENVELOPE_SIZES = (
    ('#10 — Business', 9.5, 4.125),
    ('#9', 8.875, 3.875),
    ('#6¾ — Personal', 6.5, 3.625),
    ('Monarch', 7.5, 3.875),
    ('#11', 10.375, 4.5),
    ('#12', 11, 4.75),
    ('#14', 11.5, 5),
    ('A2 — Announcement', 5.75, 4.375),
    ('A6 — Announcement', 6.5, 4.75),
    ('A7 — Announcement', 7.25, 5.25),
    ('6 × 9', 9, 6),
    ('9 × 12', 12, 9),
    ('10 × 13', 13, 10),
    ('DL', 220/25.4, 110/25.4),
    ('C6', 162/25.4, 114/25.4),
    ('C5', 229/25.4, 162/25.4),
    ('C4', 324/25.4, 229/25.4),
    ('C6/C5', 229/25.4, 114/25.4),
    ('B6', 176/25.4, 125/25.4),
    ('B5', 250/25.4, 176/25.4),
    ('B4', 353/25.4, 250/25.4),
)

def match_size(width, height):
    """Return preset index, or None. Tolerance is half a thousandth inch."""
    return next((i for i, (_, w, h) in enumerate(ENVELOPE_SIZES)
                 if abs(width-w)<=.00051 and abs(height-h)<=.00051), None)
