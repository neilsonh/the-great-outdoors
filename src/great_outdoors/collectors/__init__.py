from great_outdoors.collectors import colorado, recgov, reserveamerica, southcarolina, usedirect

COLLECTORS = {site.API: site for site in (recgov, usedirect, reserveamerica, southcarolina, colorado)}


def for_provider(provider_id):
    return COLLECTORS[provider_id.split(":")[0]]
