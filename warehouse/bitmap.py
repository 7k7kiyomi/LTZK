"""Exact dense integer bitmaps. Shared append-only mapping avoids hash collisions."""


class StableBitmapIndex:
    def __init__(self, mapping=None):
        self.mapping = dict(mapping or {})
        if sorted(self.mapping.values()) != list(range(len(self.mapping))):
            raise ValueError('Mapping must contain unique contiguous non-negative IDs')

    def encode(self, values):
        bits = 0
        for value in values:
            if not isinstance(value, str) or not value:
                raise ValueError('Identity must be a non-empty string')
            if value not in self.mapping:
                self.mapping[value] = len(self.mapping)
            bits |= 1 << self.mapping[value]
        return bits

    @staticmethod
    def count(bits):
        return bits.bit_count()
