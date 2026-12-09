"""Helpers for comma-separated tag completion, independent of Qt."""

def tag_prefix(text):
    return text.rsplit(',', 1)[-1].strip()


def complete_tag(text, choice):
    before, sep, _ = text.rpartition(',')
    return before + ', ' + choice if sep else choice


def unique_names(values):
    names = {}
    for value in values:
        if isinstance(value, str) and value.strip():
            value = value.strip()
            names.setdefault(value.casefold(), value)
    return sorted(names.values(), key=str.casefold)


def canonical_name(value, known):
    value = value.strip()
    return next((name for name in known if name.casefold() == value.casefold()), value)
