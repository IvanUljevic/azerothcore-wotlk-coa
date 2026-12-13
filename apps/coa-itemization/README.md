# CoA itemization

Audits and rebalances `item_template` stat budgets. Each item keeps its stats and their proportions; only the
totals move so the item's stats are worth its item level.

## Model

The model follows the stat weight sheet (a classic itemization cost table):

- **Budget** (`budget_from_item_level`): item level x slot modifier from `slot_modifiers` (head, chest, legs, 2H 1.0;
  shoulder, hands, feet, waist 0.75; trinket 0.7; wrist, neck, finger, back, off-hand and shield 0.55; one-hand
  weapon 0.425; ranged 0.32), times the quality share in `quality_budget` (epic 100%, rare 88.5%, uncommon 76.5%).
  An item level 60 epic chest holds 60 points, a rare one 53.1, an epic trinket 42.
- **Cost**: the straight sum of weight x value with the weights in `weights.json` (`exponent` 1.0).
- **Trinket weights** (`slot_stat_weights`): on trinkets, Attack Power costs 0.65, Spell Power 0.88 and Stamina
  1.0. Stats in `slot_passive_only_stats` (AP and spell power) use that weight only as passive stats; their stat
  procs keep the general weights, and on-use effects are priced in points as everywhere else.
- **Stat count** (`stat_count_budget`): the budget is multiplied by a share that depends on how many stats the item
  carries. Each distinct stat on the tooltip counts (caster weapon spell power included), and so does each on-use
  spell, chance-on-hit spell and equip effect. Not counted: the PvE/PvP Power tag, effects priced through
  `effect_text_costs` (stealth detection), uses that only work out of combat or seated (food and drink), and on-use
  spells on the slots in `stat_count_skip_use_slots` (trinkets).
  Shares: 1 stat 73%, 2 88%, 3 96%, 4 100%, 5 101%, 6 102%, 7 103.5%, 8 or more 104.5% (flag `stat_count:<n>`).
  Names in `stat_count_exempt` keep the full budget (Living Blood Gem, whose stacking Stamina buff would otherwise
  squeeze it out).
- **Effective item level**: the item level whose budget equals the cost.

With `budget_from_item_level` off, the budget is the client's `RandPropPoints.dbc` budget times the slot modifier and
the calibrated budget scale below, and stats combine with `exponent` (1.7095 reproduces `ItemRandomSuffix.dbc`).

## Families, groups and budget scales

An item's family is the `@tag@` that starts its description, with colour codes removed and digits replaced by `N`
(`@Mythic 7@` is `Mythic N`); items without a tag are `base`. Families map to a calibration group through
`calibration_groups` (the upgrade tiers Refined to Fabled form `upgrade`); every other family, including the
Heroic, Mythic, Ascended and keystone copies, shares `default_calibration_group` so a harder copy is measured
against the same budget as the easier one.

In the item-level model the budget scales are not used. `calibrate` measures each group's current spend against the
client budget per quality (all slots together, `slot_modifiers_fixed`, so the slot modifiers hold as written), as a
moving
median over `calibration_window` item levels, and writes `budget_scale.json`. The target budget of an item level is
the client budget times that scale, and it always grows by at least `minimum_budget_growth` per item level, so a
copy at a higher item level never gets a smaller budget. Rebalancing to these targets keeps the current power level
and moves only the items that sit away from it.

- `excluded_families` are never changed (QA by default).
- Items whose name matches `excluded_name_pattern` (`[PH]`, `PH`, `UNUSED…`, `TEST`, `Deprecated`, `PLACEHOLDER`,
  `QA`) are placeholders or test items and leave the scope.
- `--collectable` (the `itemization_l60_collectable_SELECT.sql` export) keeps only items that a loot, vendor, quest or
  CoA table hands out, that a spell creates (`Spell.dbc` create-item effects), or whose same-name copy in the same
  slot does (difficulty, keystone, upgrade and Bloodforged copies are made from a base item in C++). `--uncollectable`
  lists the in-scope items left out. Calibration takes the same filter.
  Items handed out by systems without a table always count as obtainable (`system_sources`): Worldforged and the
  upgrade tiers, greens (equipped-gear loot picks any uncommon item from the whole item table), PvP and Replica gear
  (`name_markers`, released by C++ vendor lists) and the C++ raid gear list (`AscensionRaidGearData.h`).
- `rule_overrides` force a rule for families whose name contains the marker, before loot sources: Worldforged gear
  always uses the `dungeon` window (-6% .. +4%).
- `calibration_excluded_families` (Worldforged) and the Bloodforged copies are rebalanced but left out of calibration,
  so they are measured against the normal items' budget without moving it.
- `name_filter_exempt_families` (Worldforged) skip the TBC/WotLK name filter: Worldforged reuses expansion names for
  its own gear.
- `bonus_stats` are left out of the budget and kept as they are for families whose name contains the key (none at
  the moment: Resilience counts in the budget like any other stat, Bloodforged copies included).
- `weapon_bonus_stats` (spell power) stay outside the budget on Main Hand weapons (`weapon_bonus_inventory_types`)
  and staves (`weapon_bonus_subclasses`), as on Blizzard's caster weapons; their other stats use the one-hand or
  two-hand budget. On every other weapon (One-Hand, Off Hand, other two-handers, wands and ranged) spell power
  counts in the budget like any other stat.

## Damage shields

Thorns-style equip auras (damage shield) count like a damage proc at `damage_shield_share_factor` (half) of the even
share (flag `damage_shield`; Drillborer Disk).

## Manual adjustments

`manual_adjustments` add fixed amounts to named entries after every other rule (flag `manual_adjustment`; Haunted Ring
+1 Stamina, Hit and Crit; Cloud Serpent Feather +1 MP5 and +2 Spell Power).

## Bloodforged copies

Families containing `pvp_copy.marker` (Bloodforged, Heroic Bloodforged, Bloodforged Frozen Reach) are PvP copies of
normal items: the same item with the PvE Power marker swapped for PvP Power. A copy differs from its normal item only
by that tag. With `pvp_copy.drop_own_stats`, Resilience (`pvp_copy.own_stats`) is removed from every copy (its
`stat_type` is written as 0) unless the normal item carries Resilience too; a copy left with no stats, or skipped for
another reason, still gets that UPDATE (flag `retyped_only`).

A copy whose name without `pvp_copy.name_prefix` matches a normal item with the same slot, item level and budgeted stat
types takes that item's final values (after the ladder pass), spell power on caster weapons included
(`pvp_copy.exact`), and the normal item's rule (flag `pvp_copy:<normal entry>`). With `exact` off, the copy instead
scales all budgeted stats down together until it is worth the normal item's stats (largest-remainder rounding, at most
1 point over). Copies without such a match are rebalanced on their own like normal items. A copy that would be skipped
on its own (random property or suffix, heirloom scaling, ...) is not copied either. Copies are left out of
calibration.

## Damage procs

An item with stats and a damage proc splits its budget evenly between the proc and each distinct budgeted stat:
the proc takes `1 / (distinct stats + 1)` (one stat 50%, two 33%, three 25%, four 20%) and the stats are rebalanced
to the rest (flag `damage_proc`, column `proc_share`). A damage proc is a chance-on-hit spell,
or an equip aura that procs a spell, which deals direct, weapon or periodic damage, drains health or grants extra
attacks, directly or through the spells it triggers (`Spell.dbc`). `damage_proc_overrides` sets another share for a
proc spell (`{"16408": 0.25}`); an item with several damage procs uses the largest share. Items with a damage proc
are left out of calibration so the proc share does not lower the budget of the items without one. Items with a proc and
no stats are listed but not changed. `--procs` writes one row per damage proc spell with its share, tooltip and the
items that carry it.

## Fixed stats

Some value sits outside the item's stat lines; it counts in the budget as a fixed amount (column `fixed_stats`) and only
the item's own stats are rescaled around it:

- Bonus armor (`ArmorDamageModifier`, the green armor above the item's normal armor) as stat 50 at 1/14 per point,
  added straight to the cost (`linear_stats`) instead of through the exponent.
- Passive equip stat auras, and stacking periodic equip buffs at their full stacks; on Worldforged items they count
  at `worldforged_equip_factor` (half) (Living Blood Gem: 4 Stamina x 10
  to 13 stacks, 40 to 52 Stamina).
- `on_use_overrides`: values given for named on-use spells (Fetish of the Sand Reaver: 32.1 to 39.4 spell power).
- On-use effects (`on_use`), as the linear stat `On-use Effect` (1000) worth one budget point each; see below.

Items with fixed stats are left out of calibration. `slot_stat_weights` change a stat's weight for one slot group:
Stamina on trinkets costs a full point.

## On-use effects

An item's on-use effect costs budget points (`on_use`, flag `on_use_cost:given` or `on_use_cost:formula`):

- `costs` lists the points the user gave per item name (Bloodforged copies included): one number for every rank, or
  one number per item level in ascending order (Dragon Matriarch Cloak `[3, 3, 3, 3, 4, 4, 4]`). A given cost always
  wins; a list whose length differs from the item's number of item levels stops the run. `points_per_mythic_level`
  prices by keystone level instead (Ankh of Life: Mythic 12 costs 12, heroic and mythic 0 cost 0). A given cost
  also replaces the item's damage-proc share (Shadowstrike's chance on hit costs its given 3 points, not 25% of the
  budget).
- Otherwise a stat buff costs effect x weight x duration / (cooldown + `stat_proc_chance_factor` / 1), the same
  cycle chance-on-hit stat procs use (uptime capped at 100%); resistance counts `resistance_weight` (1.0) per point
  and armor as bonus armor. Stats a use trades away count against the stats it grants. The Ascension attack power
  aura (344) counts as attack power here, attack power against a creature type `creature_attack_power_weight` (0.4).
- A spell that triggers a buff with its own value (effect 142, Grace of the Herald) prices the buff at that value.
- A maximum health increase costs health / cooldown x `health_points_per_hps` (0.09), without its duration.
- Damage costs total damage per use / cooldown x `damage_points_per_dps` (0.3). Periodic damage counts every tick;
  damage the item deals to its wearer does not.
- A debuff on enemies costs like a buff: the stat it lowers x its weight x `enemy_stat_debuff_factor` (0.2) x duration
  / (cooldown + 1.5); lowered armor counts `armor_debuff_weight` (0.14) per point and lowered resistance
  `resistance_weight`, without the factor.
- An absorb shield on the wearer costs absorb per use / cooldown x `absorb_points_per_aps` (0.7).
- Items that require a profession skill (`--profession-items`, flag `profession_free`) and their same-name copies pay
  nothing for their on-use, damage-proc or stat-proc effects; a given cost still wins.
- A use whose tooltip says it works out of combat or while seated (`free_text`) costs nothing (flag
  `on_use_cost:free`); a given cost still wins.
- `effect_text_costs` charges a fixed number of points to items whose on-use, equip or proc spell text contains the
  given words (trinkets with stealth detection: 9 points, flag `effect_cost:<points>`).
- Given costs also hold the user's categories: transforms, reforges, recalls, cosmetic and non-combat uses, PvP
  insignias and Battlemaster trinkets 0; far sight 1, levitate 2, slow fall 3; summons on trinkets 6.
- The cooldown is the item's `spellcooldown`, then the spell's own recovery, then a category cooldown of at least
  `category_cooldown_minimum_seconds` (60; shorter ones are the shared trinket lockout). Pass the export with
  `--on-use-cooldowns`; copies without their own row use the cooldown of a same-name item.
- Restores, utility, summons and cosmetic effects have no formula and stay unpriced until a cost is given.

When the on-use cost leaves less room than half of what the regular stats would get without it (`cut_below`), and the
item finds no fit, its regular stats still keep the proc floor (45% .. 55% of the budget) instead of falling back to
`no_fit`: a few points of room spread over many stats cannot round into the window.

## Base rank ratio

Higher ranks of an item (same name, slot and budgeted stat types: heroic, mythic, keystone, ascended and upgrade
tiers) follow the stat ratio of the lowest rank (by item level, then difficulty) that is not a stub; a stub rank
(two or more stats, all at most 2, such as the PvP pieces exported with 1s next to their Resilience) follows the
base too. Before fitting, each rank's budgeted stats take the base rank's export ratio, scaled to the rank's own
export value (flag `base_ratio:<entry>`; `stats_before` in the report still shows the export values). A rank whose new
values already fit is still written. Ranks with other stat types keep their own ratio; Bloodforged copies follow their
normal item.

A stub with no real rank takes the values of its `Replica` item at the same slot and item level, then of a real
same-name item there, keeping its own Resilience and its own value for stats neither has.

## Chance-on-hit debuffs

A proc that lowers an enemy's stats costs like a stat proc on the wearer, at a fifth of the value: a lowered stat is
worth its weight x `enemy_stat_debuff_factor` (0.2), armor `on_use.armor_debuff_weight` and resistance
`on_use.resistance_weight` per point, times the proc uptime, as the linear stat `Proc Debuff` (`proc_debuff_stat`,
1001). When the debuff leaves too little room, the item keeps the proc floor (45% .. 55% of the budget) like a heavy
on-use effect, instead of its export stats.

## Rank bonuses

`rank_bonuses` adds points to named items above their fit (Eskhandar's Right Claw +3 Agility, Felstriker +3 Attack
Power and +2 Expertise, Dino Wacker and Snowstalker Rifle +1 Stamina): the lowest rank that carries the stat gets
the listed points, higher ranks get them times their item level over that rank's item level (flag `rank_bonus`).

## Bloodforged copies mirror their normal

After both budget passes, every Bloodforged copy takes its normal item's final values (same name, slot, item level
and stat types), also when the normal is skipped (random stats, legendary) or kept as it is, so copies differ from
their normal item only by the PvP Power tag.

## Caster weapon spell power

Spell power on caster Main Hand weapons and staves stays outside the budget. From `caster_spell_power.min_item_level`
(61) up, it is normalized to one value per item level (`tables`): Main Hands 57 at 64 and +3.05% per item level both
ways (52 at 61, 168 at 100, 190 at 104); staves 66 at 61 (a Main Hand plus a typical off-hand), then +3.05% per item
level (240 at 104). The value is multiplied by the quality share (`quality_budget`) and an optional per-name `bonus` on
every rank (Runesword of the Red, Fang of Korialstrasz and Torturer's Mercy +10%, Hammer of the Twisting Nether +15%),
so a named weapon stays above the curve at every item level. Lower item levels and item levels above the table keep
their export value.

## Stat type changes

`stat_retypes` changes an item's stat types by name, Bloodforged copies included: each listed old type becomes the
new one, 0 removes the stat, and the types in `equal` start from the same value so they stay 1:1 (Headmaster's
Charge: Crit and Haste become Stamina equal to Spirit). Its UPDATE also writes the changed `stat_type` columns.

## Outlier stats

When an item costs at least `outlier_stat.over_budget` (100%) more than its budget and its other stats fit the budget
on their own, only the largest stat is cut and the others stay as they are (Devilsaur Claws keeps 4 Agility and loses
Hit Rating; flag `outlier_stat`). On weapons in `spell_power_first_slots` (One-Hand, Off Hand) above their window,
spell power comes down first in the same way. If no value of that stat fits, the item is rebalanced normally.

When the other stats do not fit on their own but one stat holds at least `cap_when_share_above` (half) of the
item's weighted value, that stat is first capped at the weighted value of the next largest stat, then the item is
rescaled as usual (flag `outlier_cap`; Hurley's Tankard's MP5).
An outlier cut that would leave the stat at 1 (from 2 or more) is not used; the item falls back to the cap.

## Negative stats

A negative stat is a real stat with a negative cost: its weighted value is added to the budget, so the other stats
fill the item level plus the deficit. Cost is `spend(positive stats) - sum(weight * |negative|)`; an item level 60 item
with -10 Strength gets the positive stats of a 60 + 10 budget. Negative stats are kept as they are, so a higher copy
with a larger deficit (Ashbringer -25 Stamina, Ascended Ashbringer -31) gets correspondingly more of its other stats.
An item with only negative stats is skipped as `no_stats`.

## Stat procs

Health (stat 1) costs 0.09 and Mana (stat 0) 0.07 per point. A proc that grants stats is priced as its average
value, `stat * duration / (cooldown + stat_proc_chance_factor / chance)` with the cooldown in seconds, the chance as
a fraction (10% is 0.1) and `stat_proc_chance_factor` 1.5 (one attempt per global cooldown), capped at the full stat
(100% uptime), and that value counts in the budget as a fixed amount of the stat:
only the item's own stats are rescaled around it (flag `stat_proc`, column `proc_stats`). A stat proc is a
chance-on-hit item spell, or an equip aura that procs a spell (`Spell.dbc` aura 42 or 231), which applies, directly or
through the spells it triggers, stat, rating, attack power, spell power, MP5, health, mana or block value auras.
Only auras on the caster or friendly targets count; auras on an enemy (attack power reductions) are not buffs. A buff
that raises one stat for melee and ranged (crit rating for both, attack power and ranged attack power) counts once.
Speed is the weapon's delay, or `stat_proc_attempt_interval` (1.5 seconds) off weapons.

- Chance-on-hit item spell: the item's PPM (`spellppmRate`) over the speed; without PPM the spell's `procChance`, and
  100 or more becomes the server's normalized weapon chance, speed * 1.8%. Cooldown: the spell's recovery time.
- Equip aura proc: the `spell_proc` PPM over the speed, else the `spell_proc` chance, else the spell's `procChance`.
  Cooldown: the `spell_proc` `Cooldown`.

Further rules (`stat_proc_rules`):

- Negative buff components count as negative proc stats (a buff that adds crit and removes hit).
- A spell power buff from a chance-on-hit spell (a melee hit) on a Main Hand weapon or staff stays outside the
  budget, like the spell power on those weapons.
- Spell damage for a single school counts at `single_school_factor` (0.7).
- A buff that cannot land on the wearer (target "an ally", type 21) keeps `others_only_factor` (half) of its value;
  Mana per 5 in such a buff keeps `others_mana_factor` (1/6) instead. Party buffs that include the wearer count fully.
- Conditional procs, read from the proc spell's tooltip: a proc below a health threshold (`health_threshold_pattern`)
  keeps `health_threshold_factor` (0.55); a proc on dodging, parrying or blocking (`avoid_pattern`) keeps
  `avoid_factor` (half).
- A buff of `short_buff_seconds` (3) or less keeps `short_buff_factor` (2/3) of its value; a single-school haste
  rating (melee, ranged or spell only) in such a buff keeps a further `single_haste_factor` (90%).

Situational procs and fixed stats (bonus armor, equip auras, priced on-use effects) may stay over budget until they
are rebalanced themselves (`proc_stat_floor`): when they would leave an item's regular stats below `cut_below` (50%) of
what they would get without it (their original value
or the full budget, whichever is lower), the regular stats are
set to `budget_share` (45% .. 55%, aiming for 50%) of the item's budget instead, stat ratio first, and the proc rides
on top (flag `proc_floor`; `level_after` includes the proc). Items whose proc alone exceeds the window stay `no_fit`
with their original stats.

The items named in `proc_stat_cuts` (Felstriker, Eskhandar's Right Claw, Hand of Edward the Odd, The Untamed Blade)
keep their strong procs over budget but lose part of their regular stats: `first_stat` (25%) for one stat plus
`per_extra_stat` (5%) for each further stat, measured on the stats' cost. The cut always wins as long as the stat ratio
stays within `ratio_limit` (5%):
roundings within `variance` (5%) of the target and the ratio limit come first, then the rounding within the ratio
limit closest to the target (flag `proc_cut`). Their Bloodforged copies follow through the copy rule.

`stat_proc_overrides` adjust named proc or buff spells, for behaviour the data cannot show: `points` (the whole
proc is worth this many budget points; Tide Weaver Shell 1), `uptime` (fixed share;
Lens of Questionable Visions' secondary buff fires only on the lens's own use, 25% of uses: 0.25 x 12 s / (90 s +
1.5 s) = 0.0328), `factor` (Overwatch Longrifle works only beyond 30 yards, 15%),
`chance_factor` (Sentinel Sharpshooter procs on a miss, about 5% of attacks), `ppm` (Trigdy's Pistol, 0.5 PPM) and
`ascension_attack_power` (the buff's Ascension attack power aura 344 counts as attack power). Aion of Desolation's
attack power buff comes only from the scythe's own use (10 s per enemy hit, 60 s cooldown): `uptime` 10 / 61.5 =
0.1626 for one enemy, on every rank.

Proc mana and rage restores and magic resistance buffs are priced as `value x weight x proc chance` (Mana 0.07,
`rage_weight` 1.0 per rage point, stored rage / 10, resistance `on_use.resistance_weight` 1.0), with the conditional
factors above, and count as On-use Effect points (flag `proc_effect`; Manastorm Leggings 500 x 0.07 x 5% = 1.75,
Moltenflow Tome 65 x 1 x 10% = 6.5). The proc's cooldown is the `spell_proc` `Cooldown`, else the tooltip's "once every
N sec/min" or "(N sec. internal cooldown)". An instant restore with a cooldown costs `value x weight / cooldown`
instead. `proc_rage_overrides` sets the rage per proc for named items (Spinal Reaper 10 on every rank, data 20-25:
(150 x 0.07 + 10 x 1) / 10 s = 2.05). A resistance buff with a cooldown takes the lower of its
chance and its stat-proc uptime (Fragment of K'aresh: 45 x 10 / 121.5 x 0.55 = 2.04; Moltenflow keeps 10%). Armor in
those buffs and values below 0.05 are not priced. `effect_item_costs` gives named items a fixed effect cost in the same points
(Emberweave Leggings 5: 2 per 1% fire damage x 3 stacks, -1 for the self-damage).

The duration comes from `SpellDuration.dbc`. Pass the `spell_proc` export with `--spell-procs`; without it, equip
procs have no internal cooldown. A proc with no chance or duration is flagged `stat_proc_unpriced` and left out of the
budget. On-use effects, stacks and level scaling of the buff are not priced. An item whose proc alone is worth more than
its budget cannot fit and stays `no_fit`. Items with a stat proc are left out of calibration.

## Rules

Windows are fractions of the item level (`windows`); an item already inside its window is left unchanged, any
other item is rescaled into it, choosing the rounding closest to the original stat ratio (within
`ratio_tolerance` of the best), then the one closest to the item level.

| Rule | Window |
|---|---|
| `dungeon` | -6% .. +4% of the item level |
| `raid` (World Boss included), `other` | -4% .. +6% of the item level |

Only items that require level `min_required_level` (55) to `max_required_level` (60) are read; other items and the
slots in `excluded_inventory_types` (relics: totems, librams, idols) are left out of calibration, rebalancing and
every output. TBC and WotLK items that the database lets a level 60
character equip are left out by name: `expansion-names` reads the stock AzerothCore `item_template.sql` and lists
every name whose Blizzard item needs level 61+, sits above item level 92 or has an entry of 24000 or more, unless
a vanilla item (entry below 23000) has the same name. The list applies from `excluded_names_min_item_level` (66)
upward, so Ascension's level 50-60 questing gear that reuses those names stays in.

```sh
py -3 apps/coa-itemization/itemization.py expansion-names --stock data/sql/base/db_world/item_template.sql
```

An item dropped on a raid map uses `raid`; one dropped only on dungeon maps uses `dungeon` (Map.dbc type).
Items without a dungeon or raid loot source, such as the keystone and difficulty copies the server substitutes at
drop time, take the first matching `family_rules` marker (`@Mythic 7@` is a dungeon item, `@Ascended Raid@` a raid
item); everything else uses `other`. Skipped, with the reason in the report: legendary and other unbudgeted qualities,
slots without a group, excluded families, random property/suffix items, heirloom scaling,
negative or unweighted stats. Sockets, equip and proc spells, item sets and spell power on
weapons are outside the budget and are flagged.

Items with a level ladder in `ItemStat.dbc` are rebalanced like any other item, but native item scaling
(`CoA.ItemScaling.Native`) replaces their stats with the ladder row whenever a drop gets a scaling level, so only
drops without a scaling level carry the new `item_template` stats.

When no integer rounding lands inside the window, the item takes the closest value below it and is flagged
`below_window`; `no_fit` remains only when nothing fits at all.

## Ladders

Ladders compare the items' own stats only, without procs or fixed stats, so a harder copy never shows weaker stats
than an easier one even when it carries more bonus armor; raising may push it over budget. Items with the same name,
slot and budgeted stat types form a ladder ordered by item level, then by difficulty
(Normal, Heroic, Mythic or M0, Ascended; keystone copies by their number), so keystones that share an item level stay
in order. After rebalancing, a copy whose original stats were at least those of the copy below
it but whose new stats are weaker is raised to the smallest rounding that matches the copy below, keeping its stat
mix (flag `ladder_raised`, or `ladder_unresolved` when no rounding within 25% does). Copies that were weaker by
design stay as they are.

## Special items

`--special` writes the items the budget tables cannot price fully: damage procs with their `proc_share`, other
chance-on-hit procs, on-use effects, equip
effects other than the PvE and PvP Power markers (spells 101600-101799), spell power on weapons, and the items
skipped as legendary or unbudgeted slot, random property or suffix, heirloom scaling, no budgeted
stats, negative or unweighted stats, or item level beyond the table. Spell names and tooltips come from
`Spell.dbc`. Excluded families are left out.

## Usage

1. Run the SELECT queries for the item and source exports and save the grids as CSV with a header row. HeidiSQL
   exports without quoting are accepted: commas and line breaks in names and descriptions are repaired.
2. Calibrate the budget scales from the export:

```sh
py -3 apps/coa-itemization/itemization.py calibrate --items items.csv --dbc D:/SteamLibrary/AscensionWoW/Data/dbc
```

3. Audit (writes nothing to the database):

```sh
py -3 apps/coa-itemization/itemization.py audit --items items.csv --sources sources.csv \
  --dbc D:/SteamLibrary/AscensionWoW/Data/dbc --report report.csv
```

4. Generate the UPDATE statements for the items the audit would change:

```sh
py -3 apps/coa-itemization/itemization.py generate --items items.csv --sources sources.csv \
  --dbc D:/SteamLibrary/AscensionWoW/Data/dbc --report report.csv --sql rebalance.sql --special special.csv \
  --procs procs.csv --spell-procs spell_proc.csv --on-use-cooldowns on_use_cooldowns.csv \
  --profession-items profession.csv \
  --collectable collectable.csv --restore-from applied.sql
```

Every UPDATE writes all ten `stat_value` columns of the item in their own slots (an item's stats can sit in slots 1, 2
and 10), with 0 for empty slots, so the result does not depend on what the database held before. `--restore-from` takes
a rebalance SQL that was already applied: its entries that the new run no longer edits are written back to their
original stats. Always generate from the original export, never from a database the SQL was applied to.

When `ItemStat.dbc` is present, the report also shows Ascension's stats for each item at the same item level and
their effective level. `--skip-ascension` skips reading the 236 MB file.

## Tests

`python -B tools/verify_all.py --stages harness --harness test_itemization`
