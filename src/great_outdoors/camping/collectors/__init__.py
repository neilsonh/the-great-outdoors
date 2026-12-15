from great_outdoors.camping.collectors.federal import recgov
from great_outdoors.camping.collectors.state import (
    aspira,
    baxter,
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
STATE = (usedirect, reserveamerica, camis, brandt, itinio, newjersey, southcarolina, aspira, maine, inntopia, baxter)
COLLECTORS = {site.API: site for site in FEDERAL + STATE} | {"colorado": aspira}


def for_provider(provider_id):
    return COLLECTORS[provider_id.split(":")[0]]
