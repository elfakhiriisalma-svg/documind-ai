"""Explicit edit-distance counts; aggregate errors before dividing by reference size."""

import unicodedata


def edit_distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, expected in enumerate(reference, 1):
        current = [i]
        for j, actual in enumerate(hypothesis, 1):
            current.append(
                min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (expected != actual))
            )
        previous = current
    return previous[-1]


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def recognition_counts(reference, hypothesis):
    reference, hypothesis = normalized(reference), normalized(hypothesis)
    return {
        "character_errors": edit_distance(reference, hypothesis),
        "reference_characters": len(reference),
        "word_errors": edit_distance(reference.split(), hypothesis.split()),
        "reference_words": len(reference.split()),
    }


def recognition_rates(counts):
    return {
        "cer": counts["character_errors"] / max(1, counts["reference_characters"]),
        "wer": counts["word_errors"] / max(1, counts["reference_words"]),
    }
