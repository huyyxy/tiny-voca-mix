"""Reviewed inference compatibility for released weights; training stays exact."""
from .text import frontend_fingerprint, frontend_identity

# Both phonemizers emit the same 277 acoustic symbols in the same order.
TRAINED = '85c0f8170fc3ea39f59ec8e089740aac5064c7f079466d83b7b805abf2ef3d0e'
CORRECTED = 'dc4541a924aae246cc367ac3d0e4a17dcc991cd94a34b565090bd07c915c8193'


def supports_weights(name, symbols, fingerprint):
    current = frontend_fingerprint()
    return (dict(phonemizer=name, symbols=symbols) == frontend_identity()
            and (fingerprint == current or (fingerprint, current) == (TRAINED, CORRECTED)))
