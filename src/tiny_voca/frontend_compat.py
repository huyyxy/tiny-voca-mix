"""Reviewed inference compatibility for released weights; training stays exact."""
from .text import frontend_fingerprint, frontend_identity

# Both phonemizers emit the same 277 acoustic symbols in the same order.
TRAINED = '85c0f8170fc3ea39f59ec8e089740aac5064c7f079466d83b7b805abf2ef3d0e'
PREVIOUS = 'dc4541a924aae246cc367ac3d0e4a17dcc991cd94a34b565090bd07c915c8193'
PREVIOUS_LOCAL = '243bd689e3dec367b11456e9582eea3b18ac23db28ab38c0cde1d03c1b358ce7'
CORRECTED = '7b2b266e9f1aba3b69de8c70acf6439812ce512959a84c06bdaecd749a441ba1'


FOUR_ROUNDS = 'dc2cb26597fb068a7a3263e869a3fb8cdba28895456793e0712cfc199254aaf9'

COUNTING = '77649b2a1f6486ede7112e5093492888c15bb03177036778624af4b22378a953'

# Standalone symbol spellings do not alter the ordered acoustic inventory.
# This is a distinct inference frontend, not a training-identity alias.
SYMBOL_SPELLINGS = '38e406c80837886dac0c22d60dc6fe50f5052be576ce87feda6195baff0022c5'

# Preserve annotation and checkpoint identity after a comment-only rules edit.
FINGERPRINT_ALIASES = {'f6672a4a96e49fb0a446c084dac245514064d2032ece62cea4ad273ad13cdb36': CORRECTED}


def supports_weights(name, symbols, fingerprint):
    current = frontend_fingerprint()
    return (dict(phonemizer=name, symbols=symbols) == frontend_identity()
            and (fingerprint == current
                 or (current in (COUNTING, SYMBOL_SPELLINGS) and fingerprint == FOUR_ROUNDS)
                 or (current == SYMBOL_SPELLINGS and fingerprint == COUNTING)
                 or (current in (CORRECTED, FOUR_ROUNDS, COUNTING, SYMBOL_SPELLINGS)
                     and fingerprint in (TRAINED, PREVIOUS, PREVIOUS_LOCAL, CORRECTED))))
