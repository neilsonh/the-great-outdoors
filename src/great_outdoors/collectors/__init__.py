from great_outdoors.collectors.federal import recgov
from great_outdoors.collectors.state import brandt, camis, colorado, reserveamerica, southcarolina, tennessee, usedirect

FEDERAL = (recgov,)
STATE = (usedirect, reserveamerica, camis, brandt, southcarolina, colorado, tennessee)
COLLECTORS = {site.API: site for site in FEDERAL + STATE}


def for_provider(provider_id):
    return COLLECTORS[provider_id.split(":")[0]]
