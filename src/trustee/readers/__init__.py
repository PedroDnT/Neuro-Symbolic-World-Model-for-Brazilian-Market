"""One reader for each trustee whose reports we have. READERS maps the name in trustees.csv to its reader.

A reader takes the pages of a file as (number, text) and returns the rows that they state, or raises UnknownLayout.
A trustee that is not here, such as GDC, has no reader because no development report exists: its layout is unknown.
"""
from src.trustee.readers import oliveira_trust, pentagono, trustee_dtvm, vortx

READERS = {
    "Pentágono": pentagono.read,
    "Oliveira Trust": oliveira_trust.read,
    "Vórtx": vortx.read,
    "Trustee DTVM": trustee_dtvm.read,
}
