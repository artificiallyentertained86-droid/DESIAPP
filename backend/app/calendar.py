"""Islamic calendar for Ramadan mode (DECISIONS D6.6). Umm al-Qura via `hijridate`.

Moon sighting in Pakistan can differ by a day, so the user can always switch the mode by hand.
"""

from dataclasses import dataclass
from datetime import date

from hijridate import Gregorian

RAMADAN = 9


@dataclass(frozen=True)
class HijriDay:
    year: int
    month: int
    day: int

    @property
    def is_ramadan(self) -> bool:
        return self.month == RAMADAN


def hijri(day: date) -> HijriDay:
    h = Gregorian(day.year, day.month, day.day).to_hijri()
    return HijriDay(h.year, h.month, h.day)
