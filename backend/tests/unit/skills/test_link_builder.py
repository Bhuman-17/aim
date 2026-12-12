"""
test_link_builder.py — Template links carry the user's facts; official links come only from
search results on government domains.

Called by: pytest
Calls:     app/skills/link_builder.py
Tested in: (this file)
"""

from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlsplit

from app.skills.link_builder import (
    fill_query,
    iata,
    is_official,
    query_kind,
    search_links,
    template_links,
    trip_facts,
)

DUBAI = {"destination": "Dubai", "start_date": "2026-12-25", "end_date": "2026-12-31", "party": "family"}


def test_flight_link_has_airport_codes_and_both_dates() -> None:
    links = template_links(["flight"], {**DUBAI, "origin": "Mumbai"})
    assert len(links) == 1
    url = unquote(links[0].url)
    assert "DXB" in url and "BOM" in url and "2026-12-25" in url and "2026-12-31" in url
    assert links[0].source == "template"
    assert links[0].url.startswith("https://www.google.com/travel/flights?q=")


def test_flight_link_without_origin_still_names_destination_and_dates() -> None:
    (link,) = template_links(["flight"], DUBAI)
    assert "DXB" in unquote(link.url) and "from" not in unquote(link.url)


def test_hotel_link_uses_checkin_and_checkout() -> None:
    (link,) = template_links(["hotel"], {**DUBAI, "party": "2 adults"})
    query = parse_qs(urlsplit(link.url).query)
    assert query["checkin"] == ["2026-12-25"] and query["checkout"] == ["2026-12-31"]
    assert query["group_adults"] == ["2"] and query["ss"] == ["Dubai"]


def test_no_link_is_guessed_when_facts_are_missing() -> None:
    assert template_links(["flight", "hotel"], {"destination": "Atlantis"}) == []
    # a check-in day alone: 1 night, said on the link (day run 12 Dec: real dates, shown as assumed)
    (stay,) = template_links(["hotel"], {"destination": "Goa", "start_date": "2027-01-02"})
    assert "1 night assumed" in stay.label


def test_train_and_bus_only_for_indian_city_pairs() -> None:
    facts = {"origin": "Mumbai", "destination": "Goa", "outbound": "train 2027-01-02"}
    kinds = {link.kind for link in template_links(["train", "bus"], facts)}
    assert kinds == {"train", "bus"}
    assert template_links(["train", "bus"], {"origin": "Mumbai", "destination": "Dubai"}) == []


def test_trip_facts_read_outbound_and_return_dates() -> None:
    trip = trip_facts({"outbound": "train 2027-01-02", "return": "bus 2027-01-06", "party": "2 adults"})
    assert trip.start and trip.start.isoformat() == "2027-01-02"
    assert trip.end and trip.end.isoformat() == "2027-01-06"
    assert trip.adults == 2


def test_iata_accepts_codes_and_aliases() -> None:
    assert iata("Bengaluru") == "BLR" and iata("pnq") == "PNQ" and iata("Nowhere") is None


def test_official_domains() -> None:
    assert is_official("https://u.ae/en/information-and-services/visa-and-emirates-id")
    assert is_official("https://icp.gov.ae/en/")
    assert is_official("https://www.thaievisa.go.th/")
    assert is_official("https://indianvisaonline.gov.in/")
    assert not is_official("https://www.visa-blog-dubai.com/guide")
    assert not is_official("https://gov.ae.example.com/")
    assert is_official("https://www.exteriores.gob.es/") and is_official(
        "https://www.netherlandsworldwide.nl/visa"
    )


def test_search_links_keep_only_official_visa_pages() -> None:
    results = [
        {
            "query": "Dubai tourist visa official website",
            "title": "Blog",
            "url": "https://blog.example.com/v",
        },
        {"query": "Dubai tourist visa official website", "title": "ICP", "url": "https://icp.gov.ae/en/"},
        {
            "query": "Dubai top attractions official tickets",
            "title": "Burj",
            "url": "https://www.burjkhalifa.ae/",
        },
        {
            "query": "Dubai top attractions official tickets",
            "title": "Other",
            "url": "https://x.example.com/",
        },
    ]
    links = search_links(results)
    assert [(link.kind, link.url) for link in links] == [
        ("visa", "https://icp.gov.ae/en/"),
        ("tickets", "https://www.burjkhalifa.ae/"),
    ]
    assert all(link.source.startswith("search: ") for link in links)


def test_query_kind_and_fill() -> None:
    assert query_kind("Thailand entry requirements") == "visa"
    assert query_kind("Burj Khalifa tickets") == "tickets"
    assert query_kind("GATE syllabus") == "resource"
    assert fill_query("{destination} visa", {"destination": "Dubai"}) == "Dubai visa"
    assert fill_query("{destination} visa", {}) is None


def test_government_page_beats_a_visa_partner() -> None:
    query = "Dubai tourist visa official website"
    results = [
        {"query": query, "title": "VFS", "url": "https://www.vfsglobal.com/dubaievisa"},
        {"query": query, "title": "MoET", "url": "https://www.moet.gov.ae/en/entry-requirements"},
    ]
    (link,) = search_links(results)
    assert link.url == "https://www.moet.gov.ae/en/entry-requirements"


def test_exam_dumps_and_forums_are_never_sources():
    from app.skills.link_builder import is_low_quality

    for url in (
        "https://www.originaldumps.com/aws-saa",
        "https://certstud.com/x",
        "https://www.quora.com/How-to-crack-GATE",
        "https://www.scribd.com/doc/1",
    ):
        assert is_low_quality(url), url
    assert not is_low_quality("https://aws.amazon.com/certification/certified-solutions-architect-associate/")
    assert not is_low_quality("https://gate2027.iitr.ac.in/")


def test_the_topics_own_site_is_official_and_comes_first():
    from app.skills.link_builder import official_for, search_links

    assert official_for("https://aws.amazon.com/certification/", "AWS Solutions Architect Associate")
    assert official_for("https://gate2027.iitr.ac.in/", "GATE CSE 2027")
    assert not official_for("https://gateatzeal.com/blog", "GATE CSE 2027")
    q = "AWS SAA official syllabus exam guide"
    results = [
        {"query": q, "title": "SAA study tips", "url": "https://blog.example.com/saa"},
        {
            "query": q,
            "title": "AWS Certified Solutions Architect",
            "url": "https://aws.amazon.com/certification/x",
        },
    ]
    (link,) = search_links(results, topic="AWS Solutions Architect Associate")
    assert link.url == "https://aws.amazon.com/certification/x"
    assert link.label == "Official: AWS Certified Solutions Architect"


def test_a_stay_with_only_a_check_in_day_assumes_one_night_and_says_so():
    # golden G052 "hotel in Bangalore in 2 weeks for 2 guests": real dates, stated as an assumption
    links = template_links(
        ["hotel"], {"destination": "Bangalore", "start_date": "2026-12-23", "party": "2 guests"}
    )
    (hotel,) = links
    assert "checkin=2026-12-23" in hotel.url and "checkout=2026-12-24" in hotel.url
    assert "group_adults=2" in hotel.url
    assert "1 night assumed" in hotel.label
    # nights or a length the user gave are used instead of the assumption
    links = template_links(["hotel"], {"city": "Goa", "start_date": "2026-12-23", "nights": "3"})
    assert "checkout=2026-12-26" in links[0].url and "assumed" not in links[0].label
    links = template_links(["hotel"], {"city": "Goa", "fixed_date": "2026-12-23", "duration_days": "4"})
    assert "checkout=2026-12-26" in links[0].url  # a 4-day trip is 3 nights


def test_a_visa_link_is_the_destination_countrys_own_government_site():
    # E036 / G001: the Indian consulate (cgidubai.gov.in) is not the official UAE visa page
    results = [
        {
            "query": "Dubai tourist visa official website",
            "title": "Consulate",
            "url": "https://www.cgidubai.gov.in/page/etourist-visa",
        },
        {
            "query": "Dubai tourist visa official website",
            "title": "ICP",
            "url": "https://icp.gov.ae/en/services/visit-visa",
        },
    ]
    (visa,) = search_links(results, destination="Dubai")
    assert visa.url.startswith("https://icp.gov.ae")
    only_india = search_links(results[:1], destination="Dubai")
    assert only_india == []  # better no visa link than the wrong country's
    # a destination AIm can't place keeps the general rule (any government site)
    assert search_links(results[:1], destination="Atlantis")[0].url.startswith("https://www.cgidubai")


def test_boilerplate_pages_are_never_links_or_sources():
    from app.skills.link_builder import is_low_quality

    results = [
        {
            "query": "Dubai top attractions official tickets",
            "title": "x",
            "url": "https://book.dubai-tickets.co/privacy-policy",
        }
    ]
    assert search_links(results) == []
    assert is_low_quality("https://example.com/terms-and-conditions") and is_low_quality(
        "https://a.com/cookie-policy"
    )
    assert not is_low_quality("https://www.burjkhalifa.ae/en/tickets/")


def test_visa_searches_look_at_the_destinations_government_sites():
    from app.skills.link_builder import OFFICIAL_SEARCH_DOMAINS, visa_search_domains

    assert set(visa_search_domains("Dubai")) == {"u.ae", "gov.ae"}
    assert "europa.eu" in visa_search_domains("Paris") and "gouv.fr" in visa_search_domains("Paris")
    assert visa_search_domains("Atlantis") == OFFICIAL_SEARCH_DOMAINS  # unknown: every official site


def test_a_visa_need_with_no_official_page_gets_an_official_site_search() -> None:
    # every visa result was dead or unofficial: the user still gets a way to the government site
    asked = ["Thailand tourist visa official website"]
    results = [{"query": asked[0], "title": "Blog", "url": "https://blog.example.com/thai-visa"}]
    (link,) = search_links(results, destination="Thailand", asked=asked)
    assert link.kind == "visa" and link.source == f"search: {asked[0]}"
    assert link.url.startswith("https://www.google.com/search?q=")
    assert "site%3Ago.th" in link.url
    assert link.label == "Search Thailand's official visa sites"


def test_no_official_site_search_when_an_official_page_was_found_or_the_country_is_unknown() -> None:
    asked = ["Dubai tourist visa official website"]
    found = [{"query": asked[0], "title": "ICP", "url": "https://icp.gov.ae/en/"}]
    assert [link.url for link in search_links(found, destination="Dubai", asked=asked)] == [
        "https://icp.gov.ae/en/"
    ]
    assert search_links([], destination="Atlantis", asked=["Atlantis visa official website"]) == []


def test_a_destination_in_india_by_its_country_needs_no_visa_search():
    from app.skills.link_builder import is_domestic

    assert is_domestic("Pondicherry", "India") and is_domestic("Hampi", "india")
    assert not is_domestic("Pondicherry") and not is_domestic("Kathmandu", "Nepal")


def test_a_ticket_link_keeps_the_search_order_instead_of_any_government_page() -> None:
    """Reviewer R01: a beach trip's ticket link was a state 'Raj Bhavan tour booking' page, picked
    only because it was on a government domain."""
    from app.skills.link_builder import search_links

    q = "Kerala top attractions official tickets"
    results = [
        {
            "query": q,
            "title": "Kerala attractions: timings and tickets",
            "url": "https://travel.example.com/kerala",
        },
        {"query": q, "title": "Governor's house tour booking", "url": "https://rajbhavan.kerala.gov.in/tour"},
    ]
    (link,) = search_links(results, topic="Kerala trip")
    assert link.url == "https://travel.example.com/kerala"
