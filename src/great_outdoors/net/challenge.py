SIGNS = (
    "captcha",
    "px-captcha",
    "access denied",
    "are you a robot",
    "cf-challenge",
    "just a moment...",
    "powered and protected by",
    "chlgeid",
    "bm-verify",
    "_sec/cp_challenge",
)


def looks_challenged(text):
    if text.lstrip().startswith(("{", "[", "<?xml")):
        return False
    head = text[:3000].lower()
    return any(s in head for s in SIGNS)


def cloudflare_challenge(text):
    head = text[:20000]
    return "cType: '" in head or "challenges.cloudflare.com/turnstile" in head or "cf-challenge" in head
