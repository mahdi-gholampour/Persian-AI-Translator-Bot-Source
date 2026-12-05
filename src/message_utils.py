"""Message-length helper adapted from the original utils.py."""


def split_message(message, max_length=4096):
    if max_length <= 0:
        raise ValueError("max_length must be positive")
    if len(message) <= max_length:
        return [message]
    chunks = []
    remaining = message
    while len(remaining) > max_length:
        boundary = remaining.rfind("\n", 0, max_length)
        if boundary <= 0:
            boundary = remaining.rfind(" ", 0, max_length)
        if boundary <= 0:
            boundary = max_length
        else:
            boundary += 1
        chunks.append(remaining[:boundary])
        remaining = remaining[boundary:]
    if remaining:
        chunks.append(remaining)
    return chunks
