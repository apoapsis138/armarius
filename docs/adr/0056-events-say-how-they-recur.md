---
status: accepted
---

# Events say how they recur, and no list of dates is kept

Builds on ADR 0049, ADR 0054 and ADR 0055, which stand.

A feast on a fixed date, Good Friday, a market on the first Monday of each month and the last Friday of October all come round, each by a rule of its own. Written as a fixed date, all but the first drift off their day as the saga moves on, and a holy or an evil day on the wrong date gives an aura the wrong rating.

So every **event** on the calendar, whether it is imported from a pack or a storyguide's own Calendar entry, says how it recurs by one shared value.

- **`Recurrence` in `armarius/records.py` is that value.** It names one of six ways (`once`, `yearly`, `easter`, `yearly_weekday`, `monthly_weekday`, `weekday_from`), just the fields that way needs, and the first and last years it comes, if it has any. A field the way has no use for, or a recurrence that never comes, is refused wherever one is made.
- **Its days are worked out, never kept.** `falls_on` and `next_after` in `armarius/calendarium.py` answer for any date. They look at a fixed few months, so no pack's years can make them slow.
- **An imported event is a catalog entry of kind `event`.** Its author writes the fields of the recurrence beside the event's own, as the page and book of a citation are written, and always says what kind of day it makes.
- **A Calendar entry keeps its `Recurrence` whole.** Editing how it recurs changes nothing else: the players still know of it if they did, and an aura rated for it keeps the rating.
- **An aura is rated for an event, not for a date,** so its rating counts each time the event comes round. The rating of an event whose source is out of play is kept, and counts again when the source is back.

A saga, an export or a season snapshot from before this is upgraded through `armarius/store/recurring_events.py`. Both copies of an imported event are upgraded, the saga's own and the one its pack delivered, so bringing the same pack in again finds nothing to ask about.

## Considered options

- **A list of dates for each event:** any pattern could be kept, but a saga may run for centuries, the list would end somewhere, and changing the pattern would mean replacing every date.
- **The recurrence rules of iCalendar:** a known standard, but far more than any medieval calendar needs, counted on the Gregorian calendar, and with rules that are slow to answer or never come.
- **A list of exceptions beside the rule,** for a year a market is called off: nobody has asked for one, and a Calendar entry of its own can mark the odd day.
- **Still reading the older kind, `named_day`:** two ways to write one thing for good, when no pack that uses it is published.

## Consequences

- A new way of recurring is one more word, its needed fields, and one function that finds its day in a month.
- A day that moves by a rule none of the six can say has to be marked once for each year it comes.
- A pack written with `named_day` is refused, and says which kinds there are.
- An older Armarius refuses a saga, an export or a season snapshot with events in it, and the two apps of a Remote seat must be built for the same `PROTOCOL_VERSION`.
