"""Query parameters the X embed widget signs its tweet-result requests with.

Port of the obfuscated code in platform.twitter.com/embed/embed.Tweet.*.js.
The server recomputes the values, so every number must match JavaScript bit for bit.
"""
import math
import re


_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
_UINT32 = 0xFFFFFFFF


def _js_base36(value):
    """Number.prototype.toString(36) as V8 does it: the shortest fraction that still identifies the double."""
    whole = int(value)
    fraction = value - whole
    # half an ulp of 0.0 rounds to 0, which would never end the loop
    delta = max(0.5 * math.ulp(value), math.ulp(0.0))
    digits = []
    while fraction >= delta:
        fraction *= 36
        delta *= 36
        digit = int(fraction)
        fraction -= digit
        digits.append(digit)
        if (fraction > 0.5 or (fraction == 0.5 and digit & 1)) and fraction + delta > 1:
            while digits and digits[-1] == 35:
                digits.pop()
            if digits:
                digits[-1] += 1
            else:
                whole += 1
            break

    out = ""
    while whole:
        whole, digit = divmod(whole, 36)
        out = _DIGITS[digit] + out
    out = out or "0"
    if digits:
        out += "." + "".join(_DIGITS[d] for d in digits)
    return out


def _seed(text):
    state = 9
    for char in text:
        state = ((state ^ ord(char)) * 9 ** 9) & _UINT32
    return state ^ (state >> 9)


def _random_generator(state):
    """mulberry32: yields floats in [0, 1)."""
    while True:
        state = (state + 0x6D2B79F5) & _UINT32
        x = ((state ^ (state >> 15)) * (state | 1)) & _UINT32
        x ^= (x + (x ^ (x >> 7)) * (x | 61)) & _UINT32
        yield (x ^ (x >> 14)) / 2 ** 32


def _scale(byte, low, high):
    return round(byte * (high - low) / 255 + low, 2)


def _token(tweet_id):
    return re.sub(r"0+|\.", "", _js_base36(int(tweet_id) / 1e15 * math.pi))


def _signature(tweet_id):
    random = _random_generator(_seed(tweet_id))

    def next_byte():
        return int(next(random) * 256)

    def next_value():
        product = float(tweet_id) * next_byte()
        # JS prints the shortest digits of a double padded with zeros, int(product) would print its exact value
        mantissa, _, exponent = repr(product).partition("e")
        whole, _, fraction = mantissa.partition(".")
        text = (whole + fraction.ljust(int(exponent), "0")) if exponent else whole
        tail = text[-int(_scale(next_byte(), 7, 15)):]
        # a zero byte leaves no digits, JS Number("") is 0
        number = int(tail[::-1].replace("0", "") or "0")
        return _js_base36(number * math.pi).replace(".", "8", 1)

    params = {}
    count = 0
    # the widget draws a new limit on every iteration
    while count < _scale(next_byte(), 4, 10):
        name = _js_base36(next(random))[2:8]
        params[name] = next_value()
        count += 1
    return params


def build_signed_params(tweet_id):
    return {'id': tweet_id, 'token': _token(tweet_id), **_signature(tweet_id)}
