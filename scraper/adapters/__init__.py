"""Source adapters. Each takes (session, source_config) and returns a list of Job."""
from . import successfactors, icims, workday, rss, links, bamboohr, aspnet_search, feeds, careers_page

ADAPTERS = {
    "successfactors": successfactors.scrape,
    "icims": icims.scrape,
    "workday": workday.scrape,
    "rss": rss.scrape,
    "links": links.scrape,
    "bamboohr": bamboohr.scrape,
    "aspnet_search": aspnet_search.scrape,
    "careers_page": careers_page.scrape,
    **feeds.ADAPTERS,  # hosted platforms: see the list at the top of feeds.py
}
