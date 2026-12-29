"""Timed matches: the scorecard's printed status decides what an unfinished set means (Shirin, 2026-12-28)."""
from engine import retire


def setup_function():
    retire.TIMED.clear()
    retire.ONE_SET.clear()


teardown_function = setup_function


def test_clock_only_when_time_cut_it_short():
    assert retire.is_timed("7-5 3-3", "", "Timed Match")
    assert retire.is_timed("6-2 3-6", "", "Timed Match")  # a split with no third set
    assert retire.is_timed("6-4", "", "Timed Match")
    assert not retire.is_timed("6-4 6-2", "", "Timed Match")  # played out
    assert not retire.is_timed("6-4 4-6 1-0", "", "Timed Match")
    assert not retire.is_timed("7-5 3-3", "", "Completed")
    assert not retire.is_timed("7-5 3-3", "", "")  # not read yet: never guessed
    assert not retire.is_timed("", "", "Timed Match")
    assert retire.is_timed("7-5 3-3", "", "Timed Match") == 1
    assert retire.is_timed("5-7 4-1 1-0", "", "Timed Match") == 2  # the second set was cut short, then a match tiebreak
    assert retire.is_timed("5-4 1-6 1-0", "", "Timed Match") == 3
    retire.ONE_SET.add("PRO")
    assert not retire.is_timed("6-4", "Pro", "Timed Match")


def test_status_beats_the_guess_about_retiring():
    assert retire.is_retired("7-5 3-3") and not retire.is_retired("7-5 3-3", "", "Timed Match")
    assert not retire.is_retired("2-6 3-3", "", "Timed Match")
    retire.TIMED.add("WINTER")
    assert not retire.is_retired("6-3 3-0", "Winter") and retire.is_retired("6-3 3-0", "Winter", "Retired")
    assert not retire.is_retired("6-3 6-0", "Winter", "Retired")
    assert retire.is_retired("2-6 1-3", "", "Completed")  # captains leave it on Completed


def test_standings_count_a_timed_line_as_it_stood():
    assert retire.completed("6-3 3-0", "", "Timed Match") == [(6, 3), (3, 0)]
    assert retire.completed("6-3 3-0", "", "Retired") == [(6, 3), (6, 0)]
    retire.TIMED.add("WINTER")
    assert retire.completed("6-3 3-0", "Winter") == [(6, 3), (3, 0)]
    assert retire.completed("2-6 1-3", "Winter") == [(2, 6), (1, 3)]
    assert retire.completed("6-3 3-0", "Winter", "Retired") == [(6, 3), (6, 0)]
