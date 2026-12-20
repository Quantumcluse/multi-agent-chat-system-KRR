"""
Finds the knowledge base topics that a question is about
"""
import re

# Phrase in a question -> topics in the knowledge base.
_ALIASES = {
    "neural network": ["neural networks"],
    "neural net": ["neural networks"],
    "transformer": ["transformers"],
    "transformer architecture": ["transformer architecture", "transformers"],
    "reinforcement learning": ["reinforcement learning"],
    "rl": ["reinforcement learning"],
    "machine learning": ["machine learning"],
    "ml": ["machine learning"],
    "deep learning": ["deep learning"],
    "convolutional neural network": ["convolutional neural networks"],
    "convolutional network": ["convolutional neural networks"],
    "cnn": ["convolutional neural networks"],
    "recurrent neural network": ["recurrent neural networks"],
    "recurrent network": ["recurrent neural networks"],
    "rnn": ["recurrent neural networks"],
    "lstm": ["recurrent neural networks"],
    "gru": ["recurrent neural networks"],
}

# Longer phrases come first, so "convolutional neural networks" is not also
# read as "neural networks". Word boundaries keep "rl" from matching "world".
_PATTERN = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, _ALIASES), key=len, reverse=True)) + r")s?\b"
)

STOP_WORDS = frozenset(
    "a about an and are as at be by can did do does for from give how i in is it its me of on or "
    "our please show tell that the their them this to us was we were what when where which who "
    "why will with you your".split()
)


def find_topics(text):
    """
    Find the known topics named in a text, in the order they appear

    Args:
        text (str): Question or topic name

    Returns:
        list: Knowledge base topics, without duplicates
    """
    topics = []
    for match in _PATTERN.finditer(text.lower()):
        for topic in _ALIASES[match.group(1)]:
            if topic not in topics:
                topics.append(topic)
    return topics


def keywords(text):
    """
    Split a text into lower case words, leaving out common words

    Args:
        text (str): Any text

    Returns:
        list: Words in their original order, duplicates included
    """
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP_WORDS]


def has_phrase(text, phrases):
    """
    Check if a text contains one of the phrases as whole words

    Args:
        text (str): Text to search
        phrases (iterable): Lower case words or phrases

    Returns:
        bool: True if any phrase occurs
    """
    text = text.lower()
    return any(re.search(rf"\b{re.escape(phrase)}\b", text) for phrase in phrases)
