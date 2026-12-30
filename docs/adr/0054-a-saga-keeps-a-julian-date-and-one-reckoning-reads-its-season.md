---
status: accepted
---

# A saga keeps a Julian date, and one reckoning reads its season

Builds on ADR 0043, ADR 0047 and ADR 0048, which stand.

A saga that knows only its year and season can't say what falls on a feast day, how long a journey took, or whether a full moon has passed. It needs a day, and people in Mythic Europe named their days by the Julian calendar.

So the saga keeps a **Saga date**: a year from 1 to 9999, a month, a day, and whether it is day or night.

- **It is one value,** `SagaDate` in `armarius/records.py`. It is compared and ordered by what it holds, never changed in place, and can't be made for a day the calendar lacks, such as 29 February 1221.
- **Every stamp of game time is one:** the saga's own, each Diary entry's, and when a Secret was revealed. No date means a Secret is hidden, and nothing else says so.
- **Nothing saves a season beside a date.** The season, the day of the week and Easter are worked out from it.
- **The arithmetic is the app's own,** in `armarius/calendarium.py`. A week later is seven days. A month or a season later is the same day of the month, or the month's last day where it has no such day.
- **One reckoning says which days make a season.** Spring is March to May, Summer June to August, Autumn September to November and Winter December to February. The year turns on 1 January, and a Winter keeps the year it began in, so 10 January 1221 is in Winter 1220. The reckoning is a few plain functions beside the arithmetic, and whatever needs a season or its year asks them.
- **A season advance lands on the first morning of the next season,** from any day of the one ending.

What was saved with a year and a season is given the first morning of that season. A saga file changes in its next migration. An export or a season snapshot is upgraded as it is read, and its file is left alone. `armarius/store/season_stamps.py` does all three, so a moment lands on one date whichever file it comes from. A year the calendar lacks moves to the nearest it has, so the saga still opens.

## Considered options

- **Python's `datetime.date`:** it is Gregorian. It has no 29 February 1300, and its weekdays and Easter would be wrong in every century the game is set in.
- **A count of days since some first day:** the shortest arithmetic, but a file or an export would hold a number no one can read, and a migration would have to be trusted to have counted right.
- **Keep the season and add a day of the season:** nothing to migrate, but every feast, birthday and journey would need turning into a date first, and a date and a season could disagree.
- **Save the date and the season it falls in:** a list by season would be quicker to ask for, and the two could come apart. Working the season out costs nothing worth saving.
- **Seasons by the equinoxes and solstices, or a year that turns in March:** a troupe may well want either. Whole months are easier to hold in the head at the table, and another reckoning can be added beside this one without touching what is saved.

## Consequences

- A second reckoning means another set of the same functions, chosen for a saga, and no migration.
- A saga can't be set before the year 1 or after 9999. A season advance out of the last Winter is refused.
- An older Armarius refuses a saga, an export or a season snapshot written with a date, as it does anything from a newer one.
- The months in the upgrade are written out where it is done. They say what an older file meant, so they stay as they are whatever the reckoning becomes.
