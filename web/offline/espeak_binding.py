"""Supply the Wasm backend to Misaki's original EspeakFallback conversion."""
import re
from browser_speech import english_ipa


# Misaki configures phonemizer with preserve_punctuation=True. Keep the
# same marks around eSpeak output (including punctuation inside a token).
SPOKEN_SPAN = re.compile("[^" + re.escape(';:,.!?¡¿—…"«»“”(){}[]') + "]+")


class BrowserFallback:
    def __init__(self, british, version=None):
        if british:
            raise ValueError("The announcers model uses American English")
        self.version = version
        self.british = british
        self.backend = self

    def phonemize(self, words):
        def pronounce(match):
            span = match.group()
            return re.sub(r"\S(?:.*\S)?", lambda part: english_ipa(part.group()).strip(), span)

        return [SPOKEN_SPAN.sub(pronounce, word) for word in words]
