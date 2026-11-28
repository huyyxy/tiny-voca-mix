"""Supply the Wasm backend to Misaki's original EspeakFallback conversion."""
import re
from browser_speech import english_ipa


class BrowserFallback:
    def __init__(self, british, version=None):
        if british:
            raise ValueError("The announcers model uses American English")
        self.version = version
        self.british = british
        self.backend = self

    def phonemize(self, words):
        return [english_ipa(word) for word in words]
