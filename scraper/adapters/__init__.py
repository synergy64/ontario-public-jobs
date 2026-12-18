"""Source adapters. Each takes (session, source_config) and returns a list of Job."""
from . import successfactors, icims, workday, rss, links

ADAPTERS = {
    "successfactors": successfactors.scrape,
    "icims": icims.scrape,
    "workday": workday.scrape,
    "rss": rss.scrape,
    "links": links.scrape,
}
