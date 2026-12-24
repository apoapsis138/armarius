# Threat model: Remote seats

Status: updated for the in-process host of Armarius 6 on 2026-12-23. Design: [ADR 0048](adr/0048-remote-seats-are-hosted-in-the-storyguides-app-through-one-writer.md), with the wire of [ADR 0009](adr/0009-remote-seats-are-outbound-only.md), the passcode of [ADR 0013](adr/0013-a-player-changes-their-passcode-by-sending-its-scrambled-form.md) and the storyguides of [ADR 0015](adr/0015-each-storyguide-reads-only-their-own-and-unassigned-stories.md). Terms: see GLOSSARY.md (Remote seat, Seat view, Invite, Device credential).

Every control below is marked **built**, naming its module or test, or **listener**, which means it isn't built yet and the listener may not ship without it. Nothing here claims a control that isn't in the code.

## 1. What we protect

Ranked by what a leak or a change would cost.

1. The saga's Secrets, records the players don't yet know, and one storyguide's records from another.
2. The integrity of the saga: no unauthorised edits, no lost data.
3. The storyguide's computer and the rest of their files. The listener now runs inside their desktop app, so this and the first two share one process.
4. Each player's private notes, from the other players.
5. Each player's computer, passcode and Device credential.
6. Players' IP addresses and when they play.
7. Availability on game night, the storyguide's own window included.

## 2. Who we defend against

| | Actor | What they can do with no exploit |
|---|---|---|
| A | A bad player who holds a real seat | Send any message the protocol allows, with a modified app, and guess ids |
| A2 | A storyguide's seat, in a troupe with several storyguides | The same, with a storyguide's rights over their own and unassigned records |
| B | An outsider who finds the public address | Open connections and complete the TLS handshake |
| C | Someone who steals an Invite or Device credential | Get as far as the approval or the passcode |
| D | A network eavesdropper or modifier, the tunnel provider included | See addresses, timing and sizes; drop or alter bytes |
| E | A malicious or compromised host | Send anything to a player's app |
| F | A player's own compromised computer | Everything that player can; not defended from inside the app |

An attacker who already controls the storyguide's computer or account is out of scope (SECURITY.md).

## 3. Parties and trust boundaries

```mermaid
flowchart LR
    subgraph P["A seat's computer"]
        PA["Desktop app (seat client)"]
        PK[("OS keychain: Device credential")]
        PA --- PK
    end
    subgraph T["Tunnel provider (untrusted for content)"]
        TN["HTTPS tunnel"]
    end
    subgraph H["The storyguide's computer: one Armarius process"]
        L["Listener thread: size limits, TLS, sign-in, decoder"]
        W["Single writer thread: permissions, stale check, transaction"]
        V["Seat view: read model over a read-only connection"]
        G["Qt thread: the storyguide's window"]
        S[("Saga file and Pictures")]
        HK[("OS keychain: host key")]
        L -. "B3: a Command, its actor set by the host" .-> W
        V -. "B3: only what this seat may read" .-> L
        G --> W
        W -. "B4" .-> S
        S -. "B4" .-> V
        L --- HK
    end
    PA -- "B1: WebSocket carrying pinned TLS 1.3" --> TN
    TN -- "B2: to localhost only" --> L
```

1. **B1**: a seat's desktop to the tunnel provider.
2. **B2**: the tunnel provider to the host's listener. The provider carries what it can't read or alter.
3. **B3**: the listener to the core, both ways: Commands in, the seat view out. Most controls live here.
4. **B4**: the core to the saga file and its Pictures.

In 5.x the listener was a process of its own. In Armarius 6 it is a thread of the desktop app, so no operating-system boundary lies between B2 and B4. Section 7 says what that costs.

## 4. Decisions

**The process**

- **Nothing is parsed before it is small.** The length of each message is announced and checked before a byte of it is read (built: `remote/secure.py`, `tests/test_remote_secure.py`), and `remote/limits.py` holds the smaller size a seat's message may have (built: `remote/protocol.py`, `test_threat_model_refusals_before_and_after_sign_in`).
- **No work before the handshake.** Until the pinned TLS handshake completes, a connection costs a counted place and nothing else. Until sign-in completes it may only redeem an Invite, sign in or ask for a reset (built: `remote/host.py`, `test_threat_model_refusals_before_and_after_sign_in`).
- **The decoder is strict and fuzzed.** A message is a known type with known fields of the right type and size, or it is refused; no deserialiser that can run code; every id is a plain id (ADR 0028). A fuzz test feeds it mutated and random bytes and requires a refusal, never another exception (built: `remote/protocol.py`, `test_wire_decoder_fuzz_never_raises_outside_protocol_error`, `test_wire_decoder_refuses_bad_ids_and_id_in_create_fields`).
- **The listener thread never touches Qt or the write connection.** It reads through a read-only `SagaReader` and changes the saga only by `SingleWriter.submit`. An exception in one seat's handler ends that seat, never the thread (built: `remote/host.py`, `tests/test_import_contracts.py`, `tests/test_remote_host.py`).
- **The decoder builds Commands; a seat never does.** The Command's `actor` is the signed-in connection's, never a field of the message, and nor is anything that names code, such as a season advance's steps (built: `remote/protocol.py`, `test_wire_decoder_refuses_bad_ids_and_id_in_create_fields`).

**What a seat reads**

- **One read model.** Everything a seat is sent comes from `seat_view` (`armarius/seats/`), taken from the data itself, never hidden by how it is drawn. The storyguide's own window follows the same rule: ADR 0015 makes no exception for the host.
- **Fail closed.** A table names each kind of record and each field, with who may read it and who may change it. A kind or field with no entry reaches nobody, and `tests/test_seat_view.py` fails until it has one (built).
- **Withholding doesn't show.** A hidden link reads as no link and hidden Secrets are left out of their list, so the view a player holds is the one they'd hold if there were nothing to hide.
- **A Diary entry keeps the ids of the records it is about, and the role its change was asked for in.** A storyguide reads an entry only if they run every one of them, even one for a change they asked for. A player reads only the entries for changes they asked for as a player, and only while they play every record it is about: that they can read a record isn't enough, since its entries are in its storyguide's words. An entry with no such list, from before it was kept, and one about a record since removed are read by nobody, the host's own window included, and a new record given a removed one's id shows none of what was said of the old one (built).
- **A character's type and year of birth are read by whoever can read the character**, as their Characteristics are, and changed by the player who plays them or their storyguide. Their age is worked out from the saga's year, which every seat has, and is never sent as a field of its own. A character nobody plays and the players don't know shows neither (built: `seats/fields.py`, `test_who_may_put_which_record`, `test_each_marked_word_reaches_only_the_seats_that_may_read_it`).
- **Who holds a character's voting sigil is a link**, read as none by whoever can't read the holder, as a character's covenant is. Their House, and what gave them each thing they have for free, are read by whoever can read the character (built: `seats/fields.py`, `tests/test_seat_view.py`).
- **A character's Personality Traits and Reputations are read by whoever can read the character**, those a Virtue or Flaw gives included, since they are worked out from entries the same readers see. One the players mustn't know of belongs in a Secret (built: `seats/fields.py`, `test_each_marked_word_reaches_only_the_seats_that_may_read_it`).

**What a seat changes**

- **One permission rule per Command**, in one table (`commands/permissions.py`), asked inside the writer's transaction, so it judges the saga the change would land on. A Command with no rule is refused to everyone, the host's desktop included (built).
- **The order of refusals** is: revoked, role changed, not permitted, stale, invalid. Each says the least it can: "not permitted" never says which record or why.
- **Hidden values are put back.** An edit is laid over the saga's own record, so what its sender may not change keeps its value: a player's Secrets are ignored, and a hidden link an editor saw as none stays (built).
- **A storyguide who also plays is one or the other.** In the storyguide role, a character of theirs that another storyguide runs is to them as to anyone; they read its notes and change it by switching to the player role (built).
- **A guessed id teaches nothing by its version, by a link or by an edit.** A record the actor can't read counts as absent when the Command's rule is asked and when the versions they read are checked. A new link to one gets the same words as a link to nothing, and so does a portrait their view doesn't show. `Create` carries no id on the wire and the writer assigns a fresh random id inside the transaction, never reusing live or deleted ids; `Put` on an absent or hidden id returns the identical refusal (built: `tests/test_seat_permissions.py`, `tests/test_saga_store.py`). A new Picture upload Command is held for the portrait port (deferred).
- **A link is cleared only by who saw it.** A link to a record made known since the view was sent looks like none to its sender, so clearing one needs the linked record among those the Command read (built).
- **A storyguide's seat may advance the season**, whoever runs the records, because the season is worked on the host from the whole saga and the seat is told only what its seat view holds. A player may not.
- **A roll is asked for only by whoever runs or plays the character**: a spell cast, an Ability used, a bare Characteristic roll (an Ability roll with `ability_id` left out), or a Personality Trait or a Reputation rolled. Reading them isn't enough, and a character the seat can't read is refused as one that isn't there. One rule covers every such Command (built: `test_who_may_roll_for_which_character`, `test_bare_characteristic_roll_command_and_refusals`). The host throws the die, and works out the total from the saga as it is when it is thrown; a refused roll throws none (built: `test_an_ability_roll_that_cant_be_made_is_refused_and_throws_nothing`). An Ability roll applies only `Modifier`s aimed at that Ability (or untargeted ones), includes botch-dice `Modifier`s floored at zero, and refuses any Supernatural-type Ability with no experience regardless of its entry's flags (built: `test_targeted_ability_and_botch_dice_modifiers_apply_through_roll_ability`, `test_supernatural_ability_with_no_experience_is_refused_by_type`). A roll with no Ability takes no `detail`, no `specialty`, no untrained botch dice and no Ability-aimed `Modifier`, and refuses a message that names a `detail` or claims a `specialty` in both `RollAbility` and `BaseBotchDiceMsg` before any die is thrown (built: `test_bare_characteristic_roll_command_and_refusals`, `test_bare_characteristic_roll_and_older_ability_message_over_wire`). The roll goes back to the asker and to the host's own app, and to no other seat until who may see it is settled (built: `remote/host.py`, `test_seat_create_put_cast_switch_and_season_commands_over_wire`).
- **The asker may set the Ease Factor, change the botch dice and say the roll can't botch**, a player for their own character included, as they would at the table. Nothing checks that it is fair: the roll carries what was asked, so the storyguide's app can show it.
- **The asker may claim circumstances on any roll**, such as that it involves sight, a player for their own character included. Whether one is so is the troupe's call; the host checks only that it would change the roll, because a held Virtue or Flaw, or that kind of roll, declares it for one of the totals the roll is made of. Any other claim is refused in one set of words that never repeats it, whether an entry not held, another total or nothing at all declares it, in the roll and in the question about its base botch dice alike, and no die is thrown (built: `RollCommand.claimable` in `commands/rolling.py`, `test_a_circumstance_nothing_declares_is_refused_and_throws_nothing`). A claim on an Art a spell compares and doesn't use counts too, and is shown apart from the total (built: `test_a_claim_on_an_art_a_spell_compares_is_shown_though_another_is_used`). Each claim that counts is a cited line of the roll, and the roll names what was claimed to its asker and to the host's own app (built: `test_a_claimed_circumstance_counts_once_on_every_roll`, `test_claimed_circumstances_over_wire`). A message without the field claims nothing.
- **A Personality roll or a Reputation's names an Ease Factor its table has**, and any other is refused. Each is always a stress die and no aura changes it, so the message has no field for either. A Trait is named by its name, and a Reputation by its content, its type and the held entry that gives it; a refusal repeats none of those, only the Ease Factor, and one the character doesn't have is refused in the same words whatever is wrong with its name (built: `rules/personality.py`, `rules/reputations.py`, `test_a_personality_roll_adds_the_trait_alone`, `test_a_reputation_that_cant_be_rolled_throws_nothing`, `test_personality_and_reputation_rolls_over_wire`).
- **Personality Traits are the player's**, changed by a plain edit whichever state the character is in. No record can hold one past 6 either way, so a message with one is refused as malformed (built: `test_who_may_put_which_record`, `test_a_trait_is_kept_from_minus_six_to_six_and_no_further`, `test_personality_and_reputation_rolls_over_wire`).
- **Only the storyguide who runs a character gives them a Reputation by hand or changes one.** A player's `Put` or `Create` that differs there is refused. What a held Virtue or Flaw gives isn't on the record, so no edit can raise it or take it away: it goes when the entry does (built: `seats/fields.py`, `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`, `test_a_held_entry_gives_its_reputations_while_it_is_held`).
- **A seat may ask for a roll's base botch dice before making it.** The question carries the roll as it would be sent and meets the same rule, the same stale check and the same refusals in the same words, so it says nothing the roll wouldn't. The writer's own record of who holds a seat, and as what, decides who is asking (built: `test_who_may_roll_for_which_character`, `test_an_ability_roll_that_cant_be_made_is_refused_and_throws_nothing`). It is answered on the host's thread from its read-only connection, so it throws nothing and isn't queued with the Commands (built: `commands/questions.py`, `test_the_base_botch_dice_are_answered_as_the_roll_would_be`). Revoking a seat closes it to questions before it waits for the open transaction (built: `test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before`).
- **A roll's answer, a refusal included, and its base botch dice are dropped if the seat's role has changed or it has been revoked since it asked**, because they say what is on a character the new role may not read. The host's own app still has the roll, and the audit log has its entry though the connection has closed (built: `test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before`).
- **Confidence is spent on a roll only by whoever asked for it**, in the role they asked in, and only while they may still roll for the character. A roll is named by a random id that its asker and the host's own app alone are told. Anyone else who may act for the character is refused in the same words as for a roll that isn't there, so they don't learn that one was made (built: `commands/confidence.py`, `test_only_whoever_asked_for_a_roll_may_spend_confidence_on_it`). The roll as amended, under the same id, goes to its asker and to the host's own app, as the roll did, (built: `remote/host.py`, `test_confidence_is_spent_and_awarded_over_wire`), and is dropped like it if the seat's role has changed (built: `test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before`).
- **The writer holds the latest roll each asker made for each character, in memory alone.** It is replaced when that asker rolls for the character again, and by no one else's roll, since losing it would tell them that one was made. It is gone when the app closes, when its seat is revoked, when the character is removed, and when a season is undone, since that gives back the points spent on it. It changes only once a Command has committed, so a refused spend, or one that couldn't be saved, leaves both the roll and the points as they were (built: `commands/writer.py`, `test_a_roll_takes_points_up_to_the_score_in_all`, `test_a_point_spent_adds_three_and_judges_the_roll_again`, `test_a_character_made_again_has_no_roll_to_spend_confidence_on`, `test_a_season_undone_lets_no_roll_have_a_point_it_gave_back`).
- **Only the storyguide who runs a character awards them Confidence Points or raises their Score**, never the player who plays them (built: `test_only_a_characters_storyguide_awards_or_raises_their_confidence`). The points gained, the points spent and the raises are read by whoever can read the character, and no edit changes them, a storyguide's included: only those Commands do (built: `seats/fields.py`, `test_an_edit_keeps_what_its_player_couldnt_see_or_change`, `test_a_storyguides_edit_keeps_a_link_only_another_storyguide_may_see`).
- **No plain edit adds a catalog id that names nothing loaded**, a storyguide's and the host's own included. A `Put` or `Create` that adds one as a House, a Virtue or Flaw, an Ability, a spell, a Reputation's type or what gave something for free is refused as invalid, in words that say which and don't repeat the id. So is a loaded id of the wrong kind, though an entry of any kind may be what gave something. As many as are already saved in the same place may stay, and no more, so a character can still be edited once a pack is gone (built: `commands/edits.py`, `test_an_edit_adds_no_id_the_catalog_lacks_and_keeps_one_already_there`, `test_who_may_put_which_record`).
- **A character's type is one of the book's four.** Any other is refused as invalid at the store's door, whichever seat sent it, and nothing is written (built: `test_a_type_or_year_of_birth_the_saga_cant_hold_is_refused`).
- **Only a storyguide switches a rule on or off** for the saga, the one that enforces the creation rules included (built: `test_who_may_advance_the_season_or_switch_a_rule`). With Stress dice switched off, a seat that asks for a stress die is thrown a simple one, and its answer says so (built: `test_ability_roll_and_its_base_botch_dice_over_wire`).
- **What creation counts is closed to a player's plain edit.** A `Put` or `Create` that alters a Characteristic, or says whether the character is In Creation, is refused in words that name only the field, whichever state the character is in; one that leaves them alone still applies. Only a field every reader reads whole may be closed, since the refusal says it differs. The storyguide's edit stays open (built: `Field.closed` in `seats/fields.py`, `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`, `test_a_field_that_can_hide_something_cant_be_closed`).
- **Whoever runs or plays a character takes their creation's steps**: buying a Characteristic, choosing a House, spending experience, taking a starting spell, declaring a year's lab seasons, taking any of them back, asking how each step stands, and finishing. It is the rule for a roll, and someone else's character, a hidden one and an absent one are refused alike. All are refused once the character is In Play (built: `test_who_may_buy_check_and_finish_for_which_character`).
- **A player chooses a House only through the choose-House message (`ChooseHouse`), and what it gives is marked only by that Command or the storyguide's own edit.** The House is closed to a player's plain edit and open to the storyguide's. So is the part of their Virtues, Flaws, Spells and Abilities that says it was given: a player can't add such a mark, take one away, alter one or drop what carries it, by a `Put` or a `Create`, and can still edit the Spells and Abilities beside it. The Command writes the marks from the catalog, and a message has no field for one (built: `Field.fixed` in `seats/fields.py`, `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`, `test_choosing_a_house_over_wire`).
- **A character's Virtues and Flaws are closed to a player's plain edit**, whichever state the character is in. A `Put` or `Create` that alters the list is refused in words that name only the field, one that leaves it alone still applies, and the storyguide's own edit stays open (built: `Field.closed` in `seats/fields.py`, `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`).
- **A Virtue or Flaw is taken or dropped one at a time, by a message of its own** (`TakeVirtueOrFlaw`, `DropVirtueOrFlaw`). In Creation, whoever runs or plays the character may; In Play, only a storyguide who runs them, so finishing creation ends the player's say. Someone else's character, a hidden one and an absent one are refused alike (built: `commands/permissions.py`, `test_who_may_take_or_drop_a_virtue_or_flaw`). A message names a catalog id and what fills its blank, and has no field for a mark: what is taken In Creation is never free, and what is taken In Play is marked by the host as gained there (built: `rules/taking.py`, `test_taking_and_dropping_over_wire`). An id the catalog has no Virtue or Flaw for and one more than the entry may be taken, in all or with the same detail, are refused, and no refusal repeats the id (built: `test_a_take_or_drop_the_rules_dont_know_is_refused`, `test_one_is_taken_as_often_as_its_entry_says_and_no_more`). In Creation the answer carries how the character's Virtues and Flaws then stand, worked out over what their player may read, and what the catalog lacks is told of without its id (built: `rules/virtue_points.py`, `test_buying_checking_and_finishing_creation_over_wire`, `test_what_was_free_or_gained_later_is_outside_the_points`).
- **While a character is In Creation, their Arts, Abilities and spells are changed by Commands of their own and not by a player's plain edit.** `SpendCreationXp` adds experience to an Art or an Ability with a line in the creation ledger that says which budget paid, and `RefundCreationXp` takes both back. A `Put` by a player that alters the experience, or adds, drops or renames an Art, an Ability or a spell, is refused, and one that changes only a specialty, or their order, applies. No player makes a character already In Creation, so a `Create` is held to what an edit In Play is. The storyguide's edit stays open, and what it gives with no line is marked `☞`. In Play a player's edit of an Art, an Ability or a spell is as open as it was, but for what was given (built: `Field.fixed` in `seats/fields.py`, `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`, `test_every_overspend_is_marked_and_a_strict_saga_holds_it_back`).
- **No edit changes the creation ledger, a storyguide's included**: it is put back as the saga has it, as spent Confidence is. Whoever can read the character reads it, each line's note included, so a note is no place for a secret (built: `test_an_edit_keeps_what_its_player_couldnt_see_or_change`, `test_a_storyguides_edit_keeps_a_link_only_another_storyguide_may_see`, `test_each_marked_word_reaches_only_the_seats_that_may_read_it`).
- **A spend names a budget the catalog has and an Art or an Ability it has, and a refund a line the ledger has.** Anything else, an amount under 1, an Ability that comes in kinds with none named, and Latin as a native language are refused, in words that repeat no unknown id. The decoder refuses an amount over 10,000. A refund takes back no more than its line paid, and never what was given for free (built: `rules/experience.py`, `test_what_a_spend_must_name_and_what_a_refund_leaves`, `test_an_art_is_bought_and_taken_back_like_an_ability`, `test_creation_experience_is_spent_and_taken_back_over_wire`). An answer says that the catalog has lost an Ability or a budget, and never gives its id (built: `test_a_packs_budget_is_spent_like_the_books_and_told_of_once_it_is_gone`).
- **A starting spell is taken by a Command that names a budget and a spell, and never its level.** `TakeStartingSpell` adds the spell and a ledger line with the level the catalog gives it. A spell the catalog hasn't got, one they know or have paid for, a budget that buys no spells, and any message that says a level are refused, and no refusal repeats an unknown id (built: `rules/taking.py`, `test_only_a_magus_or_whoever_it_is_opened_to_takes_starting_spells`, `test_a_starting_spell_is_taken_over_wire`). One over the highest level they may start with, or over the budget, is saved and marked, as creation advises, and the answer says what the limit is made of, all of it on a character its player reads (built: `test_a_starting_spell_over_its_limit_or_its_budget_is_saved_and_marked`).
- **A budget for magi is closed to anyone else's character.** The catalog says which character types each budget is for, and which Virtue or Flaw opens it to its holder; no message can say either. A spend from one that isn't open is refused, and what was spent before it closed is marked and can go back (built: `CreationStage.character_types`, `test_only_a_magus_or_whoever_it_is_opened_to_takes_starting_spells`).
- **The years after apprenticeship go one by one, what a year leaves goes into the next, and a message says only which year.** `DeclareLabSeasons` names a budget, an age and from 0 to 4 seasons, and a spend from such a budget names its age; the decoder refuses any other count and an age under 0 or over 1000. What a season takes, what the year gives, what the years before it left and the vis it may use are worked out from the catalog, so no message has a field for them. A year has one line of lab seasons however often it is declared. A budget with no lab seasons, one that isn't open to the character, a spend that leaves its year out, and one that says a year to a budget with none are refused (built: `rules/stage_years.py`, `test_lab_seasons_and_yearly_points_are_refused_to_whoever_has_none`, `test_what_a_year_leaves_goes_into_the_next`, `test_a_year_after_apprenticeship_is_spent_over_wire`). A year overspent, or one they haven't had, is saved and marked `✘`, and lab seasons declared after a spend can leave it so. While the years they have had aren't known, lab seasons alone are only advised on (built: `test_each_year_after_apprenticeship_has_points_of_its_own`, `test_only_a_least_ability_missed_holds_a_magus_back_and_only_in_a_strict_saga`). The years with nothing in them are answered for in one line, so an age a player sets can't make an answer long.
- **The age a magus was apprenticed at is the player's**, as their year of birth is, and an edit of either moves what their years give. Nothing spent goes with it: the budgets are worked out again and what is over is marked (built: `seats/fields.py`, `test_each_year_after_apprenticeship_has_points_of_its_own`).
- **Only the catalog says what lets a character who isn't a magus join a House.** It is a field of a Virtue or Flaw's entry, which no message can carry. Taking such an entry is the player's to choose, as creation advises, and giving it up marks the House (built: `VirtueOrFlaw.opens`, `test_a_companion_joins_a_house_only_through_what_opens_it`, `test_choosing_a_house_over_wire`).
- **Only a character's storyguide says who holds their voting sigil.** A player's edit of it is put back. A holder the storyguide's seat can't read is refused in the words for one that isn't there (built: `test_an_edit_keeps_what_its_player_couldnt_see_or_change`, `test_a_sigil_holder_who_is_hidden_is_refused_as_one_who_isnt_there`).
- **Only a storyguide moves a character back In Creation, and only finishing moves one In Play**, a storyguide's own edit included, so no one skips what finishing checks and does (built: `commands/edits.py`, `test_who_may_put_which_record`).
- **An effect of finishing creation writes with the writer's authority, whoever asked to finish.** A player who finishes sets it off though they couldn't make its changes themselves. None ships yet. Each effect added names, here, what it writes and to whose records. Neither the effects nor the checks can be named by a message (built: `test_buying_checking_and_finishing_creation_over_wire`), and a refused effect leaves the saga as it was (built: `commands/creation.py`, `test_effects_run_in_order_in_one_transaction_and_again_the_next_time`).
- **A creation answer says how each step stands, worked out from what whoever plays the character may read.** A check is given nothing else, whoever asks, so no words of one can tell of a Secret or a hidden link (built: `test_a_check_is_told_only_what_whoever_plays_the_character_may_read`). An effect has the whole character and no words of its own: the Diary, which the player reads, says only that the creation was finished, and an effect that refuses is named by its fixed step and not quoted (built: `test_effects_run_in_order_in_one_transaction_and_again_the_next_time`). An entry the app doesn't know is left off the answer (built: `test_buying_checking_and_finishing_creation_over_wire`). The answer, a refusal included, is dropped if the seat's role has changed since it asked, as a roll's is: each Command says whether its answer discloses what is on a record (built: `SagaCommand.discloses`, `test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before`).
- **A seat's Undo goes to the host** whenever another storyguide changed the saga after the advance (ADR 0048), or a record changed since is one the seat can't read, or has been removed, whoever changed it. The refusal names no record, so the list a seat is asked to confirm holds only records it can read. Only a storyguide may ask (built: `commands/permissions.py`, `SingleWriter._execute_undo`, `tests/test_season_undo.py`).
- **Only the host** admits a seat, gives it a role and revokes it. Revoking waits for the open transaction and refuses whatever that seat had queued, even if it is admitted again (built: `tests/test_single_writer.py`). A Command is refused, as stale, if its seat holds another role when it runs than when it was queued, since each role's view leaves out things an edit made from it could clear in the other: Secrets from a player's, and a character's notes from a storyguide's who doesn't run it (built). After a role change the listener sends the new view before it takes another Command (built: `remote/host.py`, `test_role_change_pushes_new_view_and_readmitting_closes_old_device`).

**Who is at the seat** (carried from 5.x)

- The host's private key lives only in the operating system's keychain, never in the save folder; with no keychain there are no Remote seats (built: `remote/identity.py`). Rotating it ends every Invite and Device credential (built: `remote/invites.py`, `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`).
- End-to-end protection is a TLS 1.3 session inside the WebSocket, pinned to the key hash the Invite carries (built: `remote/secure.py`). It proves the host to the player, not the player to the host: that comes from the Invite, then the Device credential and the passcode, all sent after the handshake.
- The pin is not a secret, and nor is a Player's id. Nothing may treat knowing either as proof of who someone is.
- An Invite may be altered on its way, so the player's app shows the host's fingerprint as six words (about 66 bits) to compare by voice (built: `remote/invites.py`, `pin_words`, `test_threat_model_refusals_before_and_after_sign_in`).
- The passcode is never sent. The host sends its salt and a fresh nonce, and the seat answers HMAC(digest, nonce + pin), so a proof made for a fake host fails at the real one. A passcode is at least 14 characters, since a fake host can guess offline (built: `remote/invites.py`, `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`).
- A Device credential is handed over once, after the storyguide approves, and kept on the host only as its SHA-256. A wrong passcode locks that device alone, with growing delays (built: `remote/invites.py`, `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`).
- A forgotten passcode is reset by the storyguide after a voice check. There is no automatic reset (built: `remote/invites.py`, `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`).
- Nothing secret goes in the outer URL or headers, which the tunnel provider logs.
- Behind a tunnel every connection comes from this computer, so the limits count the forwarded address: only the last entry of the list, the one the tunnel added, and an IPv6 address by its /64 (built: `remote/host.py`, `client_peer_key`, `test_abuse_limits_peer_key_and_loopback_websocket_over_wire`).
- The audit log sits outside the saga. It keeps who, when and which record, never passcodes, credentials or contents (built: `remote/host.py`, `test_picture_serving_and_read_only_saga_never_leak_secrets_or_paths`).

## 5. What a seat must never see

This list is carried from 5.x and is a requirement on every kind of record and every message Armarius 6 adds. The first table is what the saga keeps today; the second is held for the features that return.

| Never in a seat's data | Unless |
|---|---|
| A record not known to the players | The seat's storyguide runs it, or it is a player character |
| A link that names a record the seat can't read | |
| A Secret not yet revealed, wherever it is nested | The seat's storyguide runs its record |
| Another player's private notes, or that they exist | The seat's storyguide runs the character |
| Which storyguide runs a record, or whether it is marked known | The seat's storyguide runs it |
| Another storyguide's record, other than as the players see it | |
| A Diary entry | The seat's storyguide runs every record it is about; or its player asked for the change, as a player, and plays every one |
| The name of a picture no record in the seat's view shows | |
| Values kept unplaced from a 5.x save | |
| Passcode hashes, Device credentials, the audit log | |

`tests/test_seat_view.py` seeds a marked word in each place the saga can hold one, requires each to be in the saga, and requires none to reach a seat it is hidden from. A new hiding place joins it in the change that adds it.

| Held for when its feature returns | Never in the data of |
|---|---|
| A member, pin, roster entry, Aegis participant, invitation or giver naming an unknown record | Any seat that can't read that record |
| A Secret's tie to a story | A seat that can't read the story |
| A story's stages to come, lead, whom it involves, clock, movement, delay, dormant state, and what a stage gives away | A player |
| A place's Roll tables; a hidden research target | A player |
| A season record's lines about a character, covenant, laboratory or place | A seat that can't read it |
| Goals not shared | Another player |
| A magus's proxy directions; their standing leaning | Another player; any player |
| Betrayal marks, stance notes and another's free-proxy lines; each cast of a secret ballot | A seat that doesn't run the Tribunal |
| A Handout; another Player's grants and Shows; a Handout's links to unknown records | A Player not given it; any other Player |
| The Scenes library and a Session's prepared Scenes; a Scene's hidden aura and its true place | A player |
| A hidden Ease Factor | A player |
| A spell's or an Aegis's effects waiting on a roll for the storyguide to confirm | Any seat but that of the Session's storyguide |
| A Player's arrangement of their Handouts | Any other seat, a storyguide's included |
| A Private or Blind roll, a Whisper, or whom each is for | A Player outside its Audience |

## 6. Threats and controls

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege. Risk is likelihood and impact together, before the control: High, Medium or Low.

| Boundary | | Threat | Risk | Control |
|---|---|---|---|---|
| B1 seat to tunnel | S | A fake host (D, E) | Medium | Host key pinned (built: `test_a_wrong_pin_is_refused_before_anything_is_sent`) |
| | S | An Invite altered on its way (C, D) | Medium | Six words compared by voice; passcode sent only as a proof bound to the pin (built: `pin_words`, `passcode_proof`, `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`) |
| | T, I | Read or alter what passes (D) | Medium | TLS 1.3 end to end; a changed byte ends the session (built: `test_a_damaged_frame_ends_the_session`, `test_nothing_readable_crosses_the_pipe`) |
| | T | Replay a recorded session (D) | Low | Fresh session keys (built: `test_a_recorded_session_cannot_be_replayed_to_a_new_client`) |
| B2 tunnel to listener | S | An outsider reaches the address (B) | High | Before sign-in, only the handshake, an Invite, a sign-in or a reset (built: `test_threat_model_refusals_before_and_after_sign_in`) |
| | D | Floods, slow handshakes, idle connections (B) | High | Caps on connections, on each address and on time, with a bounded table of addresses (`remote/limits.py`), enforced on the listener thread so the storyguide's window keeps answering (built: `test_abuse_limits_peer_key_and_loopback_websocket_over_wire`) |
| | T, E | Bytes made to break the parser, now inside the storyguide's app (B, A) | High | Length checked before reading (built: `test_an_oversized_announcement_is_refused_before_it_is_read`); no message decoded before the handshake; strict, fuzzed decoder (built: `test_wire_decoder_fuzz_never_raises_outside_protocol_error`); what is left is in section 7 |
| | I | Addresses, times and sizes (D) | Low | Accepted (section 7) |
| B3 seat to writer | S | A message naming another seat as its actor (A) | High | The actor is the connection's (built: `test_wire_decoder_refuses_bad_ids_and_id_in_create_fields`). A seat can't be admitted under the host's own id or an empty one (built: `test_a_seat_cant_take_the_hosts_name`) |
| | S | A stolen Invite or Device credential (C) | Medium | Single use, 24 hours, storyguide's approval, passcode as well, revoke (built: `test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key`) |
| | E | A player changing a record that isn't theirs, taking one over, or advancing the season (A) | High | The permission table (built: `tests/test_seat_permissions.py`) |
| | E | A player raising their own Characteristics past what they paid for, at creation or In Play (A) | High | A plain edit of one is refused; the Command that buys one is refused In Play and at a score with no price, and marks what goes over (built: `test_who_may_put_which_record`, `tests/test_creation.py`) |
| | E | A player putting their character back In Creation to buy again, or In Play past a strict saga's checks (A) | Medium | The state is closed to a player's edit, and only finishing, which asks the checks, moves a character In Play (built: `test_who_may_put_which_record`, `test_every_overspend_is_marked_and_a_strict_saga_holds_it_back`) |
| | E | A player giving their character experience or a spell no budget paid for, or forging the ledger (A) | High | A plain edit of either is refused In Creation, and one of the ledger is put back; the Command marks what goes over (built: `test_who_may_put_which_record`, `test_an_edit_keeps_what_its_player_couldnt_see_or_change`, `test_every_overspend_is_marked_and_a_strict_saga_holds_it_back`) |
| | T | A refund sent twice, taking back the line that moved into its place (A, by mistake) | Low | The first changes the version the second read, so the second is stale (built: `test_creation_experience_is_spent_and_taken_back_over_wire`) |
| | E, T | A player giving themselves more points for a year, by a count of lab seasons under 0, a year they haven't had, or an earlier apprenticeship (A) | Medium | The count is refused, the year gives nothing and is marked, and every budget is worked out again from the age (built: `test_each_year_after_apprenticeship_has_points_of_its_own`, `test_a_year_after_apprenticeship_is_spent_over_wire`) |
| | E, T | A player claiming that something they took was free, or keeping what a House gave after leaving it (A) | Medium | No message has a field for a mark, the marks and what carries them are fixed to a player's edit, choosing again takes back all any House gave, and what a House gave that isn't theirs is marked `✘` (built: `test_who_may_put_which_record`, `test_changing_house_takes_back_only_what_the_old_one_gave`, `test_what_a_house_gave_a_magus_is_marked_once_it_isnt_theirs`) |
| | E, T | A seat making another's character a child or a magus, by its year of birth or type, to change its totals (A, A2) | Medium | The same table (built: `test_who_may_put_which_record`) |
| | E | A storyguide's seat changing another storyguide's record, or handing over one it doesn't run (A2) | Medium | The same table; the host's desktop is held to it too (built) |
| | E | A Command added later with no thought for seats (A) | Medium | No rule, no change, and a test that names it (built) |
| | T | An edit that drops or rewrites what its sender couldn't see (A, by mistake) | High | Put back from the saga's record (built) |
| | E, T | A player adding to their own Confidence, by an edit, an award or a raise, or getting a spent point back (A) | Medium | No edit changes those fields, and only the character's storyguide awards or raises (built: `test_only_a_characters_storyguide_awards_or_raises_their_confidence`, `test_an_edit_keeps_what_its_player_couldnt_see_or_change`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`) |
| | E | A player giving their character a Reputation, or raising one (A) | Medium | Closed to a player's edit (built: `test_who_may_put_which_record`, `test_a_new_character_takes_no_storyguides_fields_from_its_player`) |
| | T | A spend sent twice, or landing on a roll made since (A, by mistake) | Low | It names its roll, and the first changes the version the second read (built: `test_a_point_spent_adds_three_and_judges_the_roll_again`) |
| | T | A change landing on a record changed since it was read (A) | Medium | Versions checked in the transaction (built: `tests/test_single_writer.py`) |
| | E | A revoked seat's queued Command landing (A, C) | High | Refused as revoked (built: `test_a_revoked_seats_queued_command_never_applies`, `test_a_seat_revoked_and_admitted_again_never_applies_what_it_queued_before`) |
| | I | Learning by refusals that a hidden record exists (A) | Medium | Unreadable reads as absent to the rule and the stale check; the same words for a hidden link, Picture or record changed and a missing one; `Create` carries no id and the writer assigns a fresh random id (built: `tests/test_seat_permissions.py`) |
| | R | "I never did that" (A) | Low | A Diary entry with each change, naming the seat, in the same transaction (built); the audit log for sign-ins and refusals (built: `test_picture_serving_and_read_only_saga_never_leak_secrets_or_paths`) |
| | D | Commands sent faster than they are written (A) | Medium | Messages limited per connection; a cap on each seat's unanswered Commands, so a queue can't grow in the app's memory (built: `test_abuse_limits_peer_key_and_loopback_websocket_over_wire`) |
| | T, E | A seat claiming a specialty or detail on a bare Characteristic roll, or rolling an untrained Supernatural Ability (A) | Low | Refused in both `RollAbility` and `BaseBotchDiceMsg` before any die is thrown; Supernatural Abilities with no experience are refused by type regardless of `needs_experience` (built: `test_supernatural_ability_with_no_experience_is_refused_by_type`, `test_bare_characteristic_roll_command_and_refusals`, `test_bare_characteristic_roll_and_older_ability_message_over_wire`) |
| | T, E | A seat claiming a circumstance nothing on its character declares, or one twice for a double bonus (A) | Low | Refused in both the roll and `BaseBotchDiceMsg` before any die is thrown; a repeat is refused at the decoder and in `RollCommand` (built: `test_a_circumstance_nothing_declares_is_refused_and_throws_nothing`, `test_claimed_circumstances_over_wire`) |
| | D | A roll with a vast list of circumstances, or ones that aren't plain ids (A) | Low | At most 50 plain ids, checked at the decoder and in `RollCommand` (built: `check_claimed` in `rules/context.py`, `test_claimed_circumstances_over_wire`) |
| | D | A roll that asks for a vast number of botch dice, or an Ease Factor too large to show (A) | Low | Both are bounded at the decoder, at the catalog boundary (`MOST_BOTCH_MODIFIER`), and again in `roll()` (`MOST_BOTCH_DICE`), so neither a seat's adjustment nor stacked repeatable entries can stall the writer (built: `test_ability_roll_and_its_base_botch_dice_over_wire`, `test_an_ability_roll_that_cant_be_made_is_refused_and_throws_nothing`, `test_a_cast_that_cant_be_made_is_refused_and_throws_nothing`, `test_targeted_ability_and_botch_dice_modifiers_apply_through_roll_ability`, `test_modifier_target_detail_and_cross_reference_pass`) |
| B3 view to seat | I | A Secret, an unknown record or another player's notes in the data (A) | High | The seat view and its marked-word test (built) |
| | I | A new kind or field sent before anyone decided who reads it (A) | High | Fail closed, and a test that names it (built) |
| | I | A change event naming a hidden record (A) | High | Events hold ids, so a seat is sent only that its view changed and the parts of the new view that differ, never the event (built: `test_pushed_change_events_reach_only_seats_that_can_read_them`) |
| | I | A roll's answer, or its base botch dice, naming something hidden (A) | Medium | Every line comes from what the asker sent (the aura is the one they named), from the saga's rule choices, which anyone reads, or from fields of the character that anyone who can read them may read; saved ids the catalog lacks are left out (built: `remote/protocol.py`, `test_ability_roll_and_its_base_botch_dice_over_wire`) |
| | I | Learning from a refused spend that a roll was made, or what it was (A, A2) | Low | A roll someone else asked for is refused as one that isn't there (built: `test_only_whoever_asked_for_a_roll_may_spend_confidence_on_it`) |
| | I | A picture asked for by a guessed name (A) | Low | Only names in the seat's own view are served (built: `SeatView.pictures`, `test_picture_serving_and_read_only_saga_never_leak_secrets_or_paths`) |
| | D | Views built over and over (A) | Medium | Requests limited; one view kept for each change counter (built: `remote/host.py`, `test_pushed_change_events_reach_only_seats_that_can_read_them`) |
| B4 core to files | E | A path sent as an id or a picture name (A) | High | Plain ids; pictures named by their hash (built: `store/pictures.py`, `test_wire_decoder_refuses_bad_ids_and_id_in_create_fields`) |
| | T | SQL built from what a seat sent (A) | High | Values only as parameters; table and column names only from the app's own list of kinds (built: `store/repository.py`) |
| | D | Filling the disk (A) | Medium | Message size, rate, and per-seat create caps (built: `Limits.max_creates_per_window`, `test_abuse_limits_peer_key_and_loopback_websocket_over_wire`) |
| Host to seat | all | A malicious host (E) | Medium | The seat's app checks size and shape before use, runs nothing it is sent, keeps the view in memory and draws text with no HTML (listener) |
| A seat's computer | all | Malware (F) | Low | Not defended; the storyguide can revoke the device |

### The cheapest ways to a Secret

The goal is an unrevealed Secret read by a player. Any one of these is enough:

1. **A field nobody classified reaches the view.** Cheapest, since it needs no skill, only our own slip. Fail closed plus the completeness test.
2. **Words that quote it**: a Diary line or a Command's refusal. Entries follow the records they are about; refusals name only ids their sender gave.
3. **A storyguide's seat.** Steal the Device credential **and** learn the passcode. Revoking the device ends it.
4. **Run code in the storyguide's app** through a flaw in TLS, the WebSocket library or the decoder. Costly, but it now yields everything at once: section 7.

## 7. Residual risks we accept and state plainly

- **The listener isn't isolated from the desktop.** A flaw that let bytes from the network run code would run it as the storyguide, with the whole saga, the keychain and their files in reach, and a crash or leak in the listener takes the storyguide's window with it. 5.x's separate process would have contained a crash, though not much else, since it ran as the same user with the same saga file. It is lowered by checking size before reading, by decoding no message before the handshake (the HTTP upgrade and TLS itself still read a stranger's bytes), by a strict and fuzzed decoder in a memory-safe language, by keeping the libraries that do the parsing (OpenSSL through Python, aiohttp, pydantic) up to date, and by listening only while the storyguide is hosting. It isn't removed. A host who minds can run Armarius under an operating-system account of its own.
- **A busy listener can slow the window**, since one interpreter runs both. The limits bound it.
- **Converted 5.x record ids can be guessed.** New records made in Armarius 6 get random writer-assigned ids (never chosen by a seat and never reused); records converted from 5.x keep their name-based ids, though `Put` on an unreadable id still returns the same refusal as an absent id.
- **Choosing another covenant drops a hidden one.** A player shown no covenant may choose one, and that takes the place of a link they couldn't see. Refusing would tell them it was there.
- **Some Diary entries are read by nobody.** A change has one entry, so an advanced season's, about records of two storyguides, is read by neither, and a player's own change that also read a record they don't play isn't read back by them. The entry is kept whole in the saga. Season steps will need entries of their own for each storyguide to read theirs.
- **In a saga that isn't strict, a player can finish a character who is over their points.** That is the design (ADR 0052). The answer to finishing carries the marks, to the asker alone; they aren't saved, and no one else is told.
- **A player can gain a Reputation by choosing a Virtue or Flaw that gives one.** In Creation their Virtues and Flaws are theirs to choose, over the points included, since creation advises; a broken limit is marked for the storyguide to see. The Reputation names the entry it comes from.
- **Nothing checks that the Ease Factor asked for is the fair one.** The asker says how far away the other person is, or how hard the deed, as they would at the table; the roll carries it, so the storyguide's app can show it.
- **Nothing checks that a claimed circumstance is so.** The asker says that the roll involves sight, as they would at the table; the roll names it and shows what it added, so the storyguide's app can show both.
- **A true year of birth gives a secret age away.** A storyguide whose known character is older than they seem leaves the year unset and keeps it in a Secret; the character's age then reads as unknown. The app doesn't warn them.
- **A version is a clock.** A player who can read a record sees its version move when something hidden in it changes, and the change counter move when anything does. They learn that something happened, not what.
- **A spent Confidence Point says that a roll was made.** Whoever can read a character reads the points they have spent, so a spend tells them there was a roll to spend it on, though not what it was or who asked for it.
- **Words are the writer's own.** A concept, a revealed Secret or a Diary line may name a hidden record in plain text, and nothing scans for it. A season step must word its entry only about records it changes.
- **A record assigned to someone who is no longer a storyguide** can be read whole and changed by no one until the saga keeps its Players and can treat it as unassigned.
- **ADR 0015 is kept by the app, not by encryption**: whoever holds the saga file can read every Secret in it.
- The tunnel provider sees addresses, timing and sizes, and the host sees players' addresses.
- A player who skips the voice check can be sent to a fake host, which can then guess at a weak passcode offline.
- The stored passcode digest is as good as the passcode for signing in, so the saga file must be guarded, as its Secrets need already.
- A tunnel that adds no forwarded address puts every player in one bucket for the limits.
- A compromised player's computer has what that player has.
- Availability depends on the tunnel and on the storyguide's app being open.

## 8. Alternatives considered

- **A separate listener process**, as in 5.x: isolates a crash and leaves room for a sandbox, at the price of two processes changing one saga and merging copies. ADR 0048 records why it was given up.
- **WebRTC**: drops the tunnel, but gives every player the host's address, still needs a rendezvous, fails behind some networks without a relay, and opens inbound UDP. If it is added it enters at B1 and B2 and is modelled again.
- **A headless host** isn't offered in Armarius 6 (ADR 0048), so its boundaries are gone from this model.
