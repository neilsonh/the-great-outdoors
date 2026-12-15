from great_outdoors.collectors.federal import recgov
from great_outdoors.collectors.state import (
    aspira,
    brandt,
    camis,
    inntopia,
    itinio,
    maine,
    newjersey,
    reserveamerica,
    southcarolina,
    usedirect,
)

FEDERAL = (recgov,)
STATE = (usedirect, reserveamerica, camis, brandt, itinio, newjersey, southcarolina, aspira, maine, inntopia)
COLLECTORS = {site.API: site for site in FEDERAL + STATE} | {"colorado": aspira}


def for_provider(provider_id):
    return COLLECTORS[provider_id.split(":")[0]]
