"""Reviewed inference compatibility for released weights; training stays exact."""
from .text import frontend_fingerprint, frontend_identity

# Both phonemizers emit the same 277 acoustic symbols in the same order.
TRAINED = '85c0f8170fc3ea39f59ec8e089740aac5064c7f079466d83b7b805abf2ef3d0e'
PREVIOUS = 'dc4541a924aae246cc367ac3d0e4a17dcc991cd94a34b565090bd07c915c8193'
PREVIOUS_LOCAL = '243bd689e3dec367b11456e9582eea3b18ac23db28ab38c0cde1d03c1b358ce7'
CORRECTED = '7b2b266e9f1aba3b69de8c70acf6439812ce512959a84c06bdaecd749a441ba1'


def supports_weights(name, symbols, fingerprint):
    current = frontend_fingerprint()
    return (dict(phonemizer=name, symbols=symbols) == frontend_identity()
            and (fingerprint == current or (current == CORRECTED and fingerprint in (TRAINED, PREVIOUS, PREVIOUS_LOCAL))))
