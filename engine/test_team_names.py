"""Team names say the club once (Shirin, 2026-12-30)."""
from engine.build_site import clean_team, short_team


def test_club_said_once():
    for raw, want in (("SUNNYVALE TC/SUNNYVALE MTC 18MX6.0B", "Sunnyvale MTC 18MX6.0B"),
                      ("SANTA CLARA TC/SANTA CLARA TENNIS C 18mx6.0a", "Santa Clara TC 18mx6.0a"),
                      ("WALNUT CREEK RC/Walnut Creek TC 40AW3.5B", "Walnut Creek TC 40AW3.5B"),
                      ("GILROY TENNIS CLUB/GILROY TENNIS CTR 18AM4.0A", "Gilroy Tennis Ctr 18AM4.0A")):
        assert clean_team(raw).lower() == want.lower() == short_team(raw).lower()


def test_short_club_names():
    assert clean_team("BAY CLUB SF TENNIS CW6.5B") == "Bay Club SF CW6.5B"
    assert clean_team("BAY CLUB SF TENNIS CW6.5B", once=False) == "Bay Club SF Tennis CW6.5B"
    assert clean_team("BAY CLUB SANTA CLARA CW5.5A").startswith("Bay Club Santa Clara")


def test_two_places_stay():
    assert clean_team("MOUNTAIN VIEW TC/RENGSTORFF PK 55AW7.0A").startswith("Mountain View TC/Rengstorff ")
    assert clean_team("PETALUMA TA/HORNE/PETALUMA").count("/") == 2
    assert clean_team("SAN CARLOS TC/SANTA CRUZ") == "San Carlos TC/Santa Cruz"


def test_links_keep_the_whole_name():
    assert "/" in clean_team("SUNNYVALE TC/SUNNYVALE MTC 18MX6.0B", once=False)
