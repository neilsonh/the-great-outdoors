from great_outdoors.collectors.federal import recgov
from great_outdoors.collectors.state import (
    brandt,
    camis,
    colorado,
    itinio,
    newjersey,
    reserveamerica,
    southcarolina,
    usedirect,
)

FEDERAL = (recgov,)
STATE = (usedirect, reserveamerica, camis, brandt, itinio, newjersey, southcarolina, colorado)
COLLECTORS = {site.API: site for site in FEDERAL + STATE}


def for_provider(provider_id):
    return COLLECTORS[provider_id.split(":")[0]]
