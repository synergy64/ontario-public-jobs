"""Source adapters. Each takes (session, source_config) and returns a list of Job."""
from . import successfactors, icims, workday, rss, links, bamboohr, aspnet_search, feeds

ADAPTERS = {
    "successfactors": successfactors.scrape,
    "icims": icims.scrape,
    "workday": workday.scrape,
    "rss": rss.scrape,
    "links": links.scrape,
    "bamboohr": bamboohr.scrape,
    "aspnet_search": aspnet_search.scrape,
    **feeds.ADAPTERS,  # ukg, dayforce, adp, avanti, talentpool, brantford, municipalworld
}
