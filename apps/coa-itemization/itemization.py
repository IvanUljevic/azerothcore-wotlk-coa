import argparse
import bisect
import csv
import dataclasses
from dataclasses import dataclass, field
import itertools
import json
import math
from pathlib import Path
import re
import struct
import sys

WEIGHTS_FILE = Path(__file__).with_name('weights.json')
QUALITY_COLUMNS = {2: 'uncommon', 3: 'rare', 4: 'epic'}
EPIC_QUALITY = 4
RAND_PROP_COLUMNS = ('epic', 'rare', 'uncommon')
FULL_BUDGET_GROUP = 0
SLOT_GROUPS = {
    1: 'head_chest_legs_2h', 5: 'head_chest_legs_2h', 7: 'head_chest_legs_2h', 17: 'head_chest_legs_2h',
    20: 'head_chest_legs_2h',
    3: 'shoulder_hands_feet_waist', 6: 'shoulder_hands_feet_waist', 8: 'shoulder_hands_feet_waist',
    10: 'shoulder_hands_feet_waist',
    12: 'trinket',
    2: 'wrist_neck_finger_back_offhand', 9: 'wrist_neck_finger_back_offhand', 11: 'wrist_neck_finger_back_offhand',
    14: 'wrist_neck_finger_back_offhand', 16: 'wrist_neck_finger_back_offhand', 23: 'wrist_neck_finger_back_offhand',
    13: 'one_hand_weapon', 21: 'one_hand_weapon', 22: 'one_hand_weapon',
    15: 'ranged_weapon', 25: 'ranged_weapon', 26: 'ranged_weapon',
}
MAP_TYPE_DUNGEON = 1
MAP_TYPE_RAID = 2
ITEM_CLASS_WEAPON = 2
SPELL_POWER_STATS = (41, 42, 45)
TRIGGER_ON_USE = 0
TRIGGER_ON_EQUIP = 1
TRIGGER_CHANCE_ON_HIT = 2
POWER_MARKER_SPELLS = range(101600, 101800)
SPELL_RECORD_BYTES = 936
SPELL_NAME_OFFSET = 544
SPELL_DESCRIPTION_OFFSET = 680
SPELL_EFFECT_OFFSET = 71 * 4
SPELL_AURA_OFFSET = 95 * 4
SPELL_TRIGGER_OFFSET = 116 * 4
DAMAGE_EFFECTS = frozenset((2, 7, 9, 17, 19, 31, 58, 121))
DAMAGE_AURAS = frozenset((3, 43, 53, 89))
TRIGGER_EFFECTS = frozenset((32, 64))
EFFECT_TRIGGER_SPELL_WITH_VALUE = 142
MYTHIC_LEVEL = re.compile(r'@Mythic (\d+)')
TOOLTIP_COOLDOWN = re.compile(r'once every (\d+(?:\.\d+)?) ?(sec|min)|\((\d+(?:\.\d+)?) ?sec\.? internal cooldown\)',
                              re.IGNORECASE)
STUB_STAT_VALUE = 2
SPELL_POWER_STAT = 45
INVENTORY_MAIN_HAND = 21
INVENTORY_TWO_HAND = 17
WEAPON_STAFF = 10
REPLICA_PREFIX = 'Replica '
TRIGGER_AURAS = frozenset((23, 42, 227, 231))
PROC_AURAS = frozenset((42, 231))
AURA_PROC_TRIGGER_DAMAGE = 43
MAX_TRIGGER_DEPTH = 3
SPELL_PROC_CHANCE_OFFSET = 35 * 4
SPELL_DURATION_INDEX_OFFSET = 40 * 4
SPELL_DIE_SIDES_OFFSET = 74 * 4
SPELL_BASE_POINTS_OFFSET = 80 * 4
SPELL_MISC_VALUE_OFFSET = 110 * 4
SPELL_STACK_OFFSET = 49 * 4
SPELL_ITEM_TYPE_OFFSET = 107 * 4
CREATE_ITEM_EFFECTS = frozenset((24, 157))
BONUS_ARMOR_STAT = 50
RAID_GEAR_ROW = re.compile(r'\{ (\d+), \d+ \}')
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SPELL_TARGET_A_OFFSET = 86 * 4
SPELL_RECOVERY_OFFSET = 29 * 4
SPELL_AMPLITUDE_OFFSET = 98 * 4
FRIENDLY_TARGETS = frozenset((1, 20, 21, 30, 31, 33, 37))
WEAPON_PROC_CHANCE_PER_SECOND = 1.8
ALWAYS_PROCS = 100
OTHERS_ONLY_TARGETS = frozenset((21,))
SINGLE_HASTE_STATS = frozenset((28, 29, 30))
EFFECT_APPLY_AURA = 6
EFFECT_ENERGIZE = 30
MIN_PROC_EFFECT_POINTS = 0.05
AURA_MOD_DAMAGE_DONE = 13
AURA_MOD_STAT = 29
AURA_MOD_INCREASE_HEALTH = 34
AURA_MOD_INCREASE_ENERGY = 35
AURA_MOD_POWER_REGEN = 85
AURA_MOD_ATTACK_POWER = 99
AURA_MOD_RANGED_ATTACK_POWER = 124
AURA_MOD_HEALING_DONE = 135
AURA_PERIODIC_TRIGGER_SPELL = 23
AURA_DAMAGE_SHIELD = 15
AURA_ASCENSION_MOD_SPELL_POWER_FLAT = 345
AURA_ASCENSION_MOD_ATTACK_POWER_FLAT = 344
AURA_MOD_INCREASE_HEALTH_2 = 250
AURA_MOD_MELEE_ATTACK_POWER_VERSUS = 102
AURA_MOD_RANGED_ATTACK_POWER_VERSUS = 131
AURA_MOD_SHIELD_BLOCKVALUE = 158
AURA_MOD_RATING = 189
AURA_MOD_RESISTANCE = 22
AURA_PERIODIC_DAMAGE = 3
AURA_SCHOOL_ABSORB = 69
EFFECT_SCHOOL_DAMAGE = 2
PHYSICAL_SCHOOL = 1
POWER_MANA = 0
POWER_RAGE = 1
RAGE_UNITS = 10
MAGIC_SCHOOLS = 126
ALL_STATS = -1
STAT_AURA_STATS = {0: 4, 1: 3, 2: 7, 3: 5, 4: 6}
SINGLE_STAT_AURAS = {AURA_MOD_INCREASE_HEALTH: 1, AURA_MOD_ATTACK_POWER: 38, AURA_MOD_RANGED_ATTACK_POWER: 39,
                     AURA_MOD_SHIELD_BLOCKVALUE: 48}
ON_USE_STAT_AURAS = {aura: stat for aura, stat in SINGLE_STAT_AURAS.items() if aura != AURA_MOD_INCREASE_HEALTH}
ON_USE_STAT_AURAS[AURA_ASCENSION_MOD_ATTACK_POWER_FLAT] = 38
HEALTH_AURAS = frozenset((AURA_MOD_INCREASE_HEALTH, AURA_MOD_INCREASE_HEALTH_2))
POWER_STAT_AURAS = {AURA_MOD_INCREASE_ENERGY: 0, AURA_MOD_POWER_REGEN: 43}
SPELL_POWER_AURAS = frozenset((AURA_MOD_DAMAGE_DONE, AURA_MOD_HEALING_DONE, AURA_ASCENSION_MOD_SPELL_POWER_FLAT))
RATING_GROUPS = (
    ((1,), 12, ()), ((2,), 13, ()), ((3,), 14, ()), ((4,), 15, ()),
    ((5, 6, 7), 31, (16, 17, 18)), ((8, 9, 10), 32, (19, 20, 21)), ((14, 15, 16), 35, ()),
    ((17, 18, 19), 36, (28, 29, 30)), ((23,), 37, ()), ((24,), 44, ()),
)
LADDER_HEADROOM = 1.25
SCALES_FILE = Path(__file__).with_name('budget_scale.json')
FAMILY_TAG = re.compile(r'@([^@]*)@')
KEYSTONE_TAG = re.compile(r'Mythic (\d+)')
DIFFICULTY_RANKS = {'Heroic': 1, 'Mythic': 2, 'Ascended': 3}
COLOR_CODE = re.compile(r'\|c[0-9A-Fa-f]{8}|\|r')
BASE_FAMILY = 'base'
ANY = '*'
ITEM_STAT_FIELDS = 39
STAT_SLOTS = 10
COPY_OVERSHOOT = 1.0
SQL_ENTRY = re.compile(r'WHERE `entry` = (\d+);')
MAX_SCALES = 2000
MAX_COMBINATION_STATS = 6
NAMES_FILE = Path(__file__).with_name('expansion_names.txt')
STOCK_ROW = re.compile(r"^\((\d+),-?\d+,-?\d+,-?\d+,'((?:[^'\\]|\\.)*)',(.*)$")
VANILLA_LAST_ENTRY = 23000
EXPANSION_FIRST_ENTRY = 24000
VANILLA_MAX_ITEM_LEVEL = 92
VANILLA_MAX_REQUIRED_LEVEL = 60


@dataclass(frozen=True)
class Item:
    entry: int
    name: str
    quality: int
    item_class: int
    subclass: int
    inventory_type: int
    item_level: int
    stats: tuple
    required_level: int = 0
    scaling_distribution: int = 0
    random_property: int = 0
    random_suffix: int = 0
    sockets: tuple = (0, 0, 0)
    equip_spells: tuple = ()
    proc_spells: tuple = ()
    use_spells: tuple = ()
    item_set: int = 0
    description: str = ''
    proc_rates: tuple = ()
    delay: int = 0
    bonus_armor: float = 0.0
    slots: tuple = ()
    retyped: tuple = ()
    ratio_from: int = 0
    export_stats: tuple = ()

    def stat_slots(self):
        return self.slots or tuple(range(1, len(self.stats) + 1))


@dataclass(frozen=True)
class StatProc:
    spell: int
    buff: int
    chance: float
    cooldown: float
    duration: float
    stats: tuple
    uptime: float | None
    factor: float = 1.0
    short: bool = False


@dataclass
class Result:
    status: str
    stats: tuple
    before: float | None = None
    after: float | None = None
    ratio_error: float = 0.0
    flags: list = field(default_factory=list)
    damage_procs: tuple = ()
    proc_share: float = 0.0
    proc_stats: tuple = ()
    fixed_stats: tuple = ()


@dataclass
class Weights:
    exponent: float
    stats: dict
    names: dict
    windows: dict
    max_required_level: int
    ratio_tolerance: float
    smoothing_window: int
    excluded_families: tuple
    bonus_stats: dict
    weapon_bonus_stats: tuple
    calibration_window: int
    minimum_budget_growth: float
    calibration_min_samples: int
    calibration_groups: tuple
    default_calibration_group: str
    slot_modifiers: dict
    family_rules: tuple
    excluded_names: frozenset = frozenset()
    excluded_names_min_item_level: int = 0
    min_required_level: int = 0
    excluded_inventory_types: frozenset = frozenset()
    weapon_bonus_inventory_types: frozenset = frozenset()
    damage_proc_overrides: dict = field(default_factory=dict)
    weapon_bonus_subclasses: frozenset = frozenset()
    stat_proc_attempt_interval: float = 1.5
    stat_proc_chance_factor: float = 1.5
    pvp_copy_marker: str = ''
    pvp_copy_prefix: str = ''
    pvp_copy_own_stats: frozenset = frozenset()
    rule_overrides: tuple = ()
    calibration_excluded_families: tuple = ()
    name_filter_exempt_families: tuple = ()
    others_mana_factor: float = 1.0
    short_buff_seconds: float = 0.0
    short_buff_factor: float = 1.0
    single_haste_factor: float = 1.0
    stat_proc_overrides: dict = field(default_factory=dict)
    proc_floor_cut: float = 0.0
    proc_floor_shares: tuple = (0.0, 0.0)
    proc_cut_names: frozenset = frozenset()
    proc_cut_first: float = 0.0
    proc_cut_per_extra: float = 0.0
    proc_cut_variance: float = 0.0
    proc_cut_ratio_limit: float = 1.0
    others_only_factor: float = 1.0
    health_threshold_pattern: re.Pattern | None = None
    avoid_pattern: re.Pattern | None = None
    avoid_factor: float = 1.0
    health_threshold_factor: float = 1.0
    excluded_name_pattern: re.Pattern | None = None
    slot_stat_weights: dict = field(default_factory=dict)
    slot_passive_only_stats: dict = field(default_factory=dict)
    on_use_overrides: dict = field(default_factory=dict)
    outlier_over_budget: float = 0.0
    spell_power_first_slots: frozenset = frozenset()
    linear_stats: frozenset = frozenset()
    on_use_stat: int = 0
    on_use_resistance_weight: float = 0.0
    on_use_damage_rate: float = 0.0
    on_use_absorb_rate: float = 0.0
    on_use_armor_debuff_weight: float = 0.0
    on_use_health_rate: float = 0.0
    pvp_copy_exact: bool = False
    pvp_copy_drop_own: bool = False
    on_use_creature_attack_power_weight: float = 0.0
    on_use_free_pattern: re.Pattern | None = None
    stat_retypes: dict = dataclasses.field(default_factory=dict)
    caster_spell_power_min_level: int = 0
    caster_spell_power_tables: dict = dataclasses.field(default_factory=dict)
    caster_spell_power_bonus: dict = dataclasses.field(default_factory=dict)
    proc_debuff_stat: int = 0
    enemy_stat_debuff_factor: float = 1.0
    rank_bonuses: dict = dataclasses.field(default_factory=dict)
    stat_count_budget: dict = dataclasses.field(default_factory=dict)
    stat_count_exempt: frozenset = frozenset()
    effect_text_costs: tuple = ()
    effect_item_costs: dict = field(default_factory=dict)
    rage_weight: float = 0.0
    proc_rage_overrides: dict = field(default_factory=dict)
    stat_count_skip_use_slots: frozenset = frozenset()
    on_use_min_category_cooldown: float = 0.0
    on_use_costs: dict = field(default_factory=dict)
    slot_modifiers_fixed: bool = False
    budget_from_item_level: bool = False
    quality_budget: dict = field(default_factory=dict)
    single_school_factor: float = 1.0
    worldforged_equip_factor: float = 1.0
    damage_shield_share_factor: float = 0.0
    outlier_cap_share: float = 1.0
    manual_adjustments: dict = field(default_factory=dict)
    raid_gear_entries: frozenset = frozenset()
    system_max_quality: int = -1
    system_family_markers: tuple = ()
    system_name_pattern: re.Pattern | None = None
    _slot_variants: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def load(cls, path=WEIGHTS_FILE):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        stats = {int(stat): float(entry['weight']) for stat, entry in data['stats'].items()}
        names = {int(stat): entry['name'] for stat, entry in data['stats'].items()}
        windows = {rule: (float(low), float(high)) for rule, (low, high) in data['windows'].items()}
        bonus_stats = {family: tuple(int(stat) for stat in values) for family, values in data['bonus_stats'].items()}
        loaded = cls(float(data['exponent']), stats, names, windows, int(data['max_required_level']),
                   float(data['ratio_tolerance']), int(data['smoothing_window']),
                   tuple(data['excluded_families']), bonus_stats,
                   tuple(int(stat) for stat in data['weapon_bonus_stats']), int(data['calibration_window']),
                   float(data['minimum_budget_growth']),
                   int(data['calibration_min_samples']),
                   tuple((entry['marker'], entry['group']) for entry in data['calibration_groups']),
                   data['default_calibration_group'],
                   {slot: float(entry['modifier']) for slot, entry in data['slot_modifiers'].items()},
                   tuple((entry['marker'], entry['rule']) for entry in data['family_rules']),
                   load_names(Path(path).with_name(data['excluded_names_file'])),
                   int(data['excluded_names_min_item_level']), int(data['min_required_level']),
                   frozenset(int(slot) for slot in data['excluded_inventory_types']),
                   frozenset(int(slot) for slot in data['weapon_bonus_inventory_types']),
                   {int(spell): float(share) for spell, share in data['damage_proc_overrides'].items()},
                   frozenset(int(subclass) for subclass in data['weapon_bonus_subclasses']),
                   float(data['stat_proc_attempt_interval']), float(data['stat_proc_chance_factor']),
                   data['pvp_copy']['marker'], data['pvp_copy']['name_prefix'],
                   frozenset(int(stat) for stat in data['pvp_copy'].get('own_stats', ())),
                   tuple((entry['marker'], entry['rule']) for entry in data['rule_overrides']),
                   tuple(data['calibration_excluded_families']), tuple(data['name_filter_exempt_families']),
                   float(data['stat_proc_rules']['others_mana_factor']),
                   float(data['stat_proc_rules']['short_buff_seconds']),
                   float(data['stat_proc_rules']['short_buff_factor']),
                   float(data['stat_proc_rules']['single_haste_factor']),
                   stat_proc_overrides(data['stat_proc_overrides']),
                   float(data['proc_stat_floor']['cut_below']),
                   tuple(float(share) for share in data['proc_stat_floor']['budget_share']),
                   frozenset(data['proc_stat_cuts']['items']), float(data['proc_stat_cuts']['first_stat']),
                   float(data['proc_stat_cuts']['per_extra_stat']), float(data['proc_stat_cuts']['variance']),
                   float(data['proc_stat_cuts']['ratio_limit']),
                   float(data['stat_proc_rules']['others_only_factor']),
                   re.compile(data['stat_proc_rules']['health_threshold_pattern'], re.IGNORECASE),
                   re.compile(data['stat_proc_rules']['avoid_pattern'], re.IGNORECASE),
                   float(data['stat_proc_rules']['avoid_factor']),
                   float(data['stat_proc_rules']['health_threshold_factor']))
        loaded.excluded_name_pattern = re.compile(data['excluded_name_pattern'], re.IGNORECASE)
        loaded.slot_stat_weights = {slot: {int(stat): float(weight) for stat, weight in entries.items()}
                                    for slot, entries in data['slot_stat_weights'].items()}
        loaded.slot_passive_only_stats = {slot: frozenset(int(stat) for stat in stats)
                                          for slot, stats in data.get('slot_passive_only_stats', {}).items()}
        loaded.on_use_overrides = {
            int(spell): tuple((int(stat), float(value)) for stat, value in entry['stats'].items())
            for entry in data['on_use_overrides'] for spell in entry['spells']}
        loaded.outlier_over_budget = float(data['outlier_stat']['over_budget'])
        loaded.linear_stats = frozenset(int(stat) for stat in data['linear_stats'])
        on_use = data.get('on_use', {})
        loaded.on_use_stat = int(on_use.get('stat', 0))
        loaded.on_use_resistance_weight = float(on_use.get('resistance_weight', 0.0))
        loaded.on_use_damage_rate = float(on_use.get('damage_points_per_dps', 0.0))
        loaded.on_use_absorb_rate = float(on_use.get('absorb_points_per_aps', 0.0))
        loaded.on_use_armor_debuff_weight = float(on_use.get('armor_debuff_weight', 0.0))
        loaded.on_use_health_rate = float(on_use.get('health_points_per_hps', 0.0))
        loaded.pvp_copy_exact = bool(data['pvp_copy'].get('exact', False))
        loaded.pvp_copy_drop_own = bool(data['pvp_copy'].get('drop_own_stats', False))
        loaded.on_use_creature_attack_power_weight = float(on_use.get('creature_attack_power_weight', 0.0))
        free_text = on_use.get('free_text', ())
        loaded.on_use_free_pattern = re.compile('|'.join(map(re.escape, free_text)), re.I) if free_text else None
        loaded.on_use_min_category_cooldown = float(on_use.get('category_cooldown_minimum_seconds', 0.0))
        loaded.on_use_costs = {entry['item']: entry['points'] if 'points' in entry
                               else {'per_mythic_level': float(entry['points_per_mythic_level'])}
                               for entry in on_use.get('costs', ())}
        caster = data.get('caster_spell_power', {})
        loaded.caster_spell_power_min_level = int(caster.get('min_item_level', 0))
        loaded.caster_spell_power_tables = {group: {int(level): int(value) for level, value in table.items()}
                                            for group, table in caster.get('tables', {}).items()}
        loaded.caster_spell_power_bonus = {name: float(bonus) for name, bonus in caster.get('bonus', {}).items()}
        loaded.proc_debuff_stat = int(data.get('proc_debuff_stat', 0))
        loaded.stat_count_budget = {int(count): float(share)
                                    for count, share in data.get('stat_count_budget', {}).items()}
        loaded.stat_count_exempt = frozenset(data.get('stat_count_exempt', ()))
        loaded.stat_count_skip_use_slots = frozenset(int(slot) for slot in data.get('stat_count_skip_use_slots', ()))
        loaded.effect_text_costs = tuple((entry['text'].lower(), float(entry['points']),
                                          frozenset(entry.get('inventory_types', ())))
                                         for entry in data.get('effect_text_costs', ()))
        loaded.rage_weight = float(data.get('rage_weight', 0.0))
        loaded.proc_rage_overrides = {name: float(rage) for name, rage in data.get('proc_rage_overrides', {}).items()}
        loaded.effect_item_costs = {name: float(points) for name, points in data.get('effect_item_costs', {}).items()}
        loaded.enemy_stat_debuff_factor = float(data.get('enemy_stat_debuff_factor', 1.0))
        loaded.rank_bonuses = {entry['item']: {int(stat): float(points) for stat, points in entry['stats'].items()}
                               for entry in data.get('rank_bonuses', ())}
        loaded.stat_retypes = {entry['item']: ({int(old): int(new) for old, new in entry['types'].items()},
                                               frozenset(entry.get('equal', ())))
                               for entry in data.get('stat_retypes', ())}
        loaded.slot_modifiers_fixed = bool(data['slot_modifiers_fixed'])
        loaded.budget_from_item_level = bool(data.get('budget_from_item_level', False))
        loaded.quality_budget = {quality: float(share) for quality, share in data['quality_budget'].items()}
        loaded.single_school_factor = float(data['stat_proc_rules']['single_school_factor'])
        loaded.worldforged_equip_factor = float(data['stat_proc_rules']['worldforged_equip_factor'])
        loaded.damage_shield_share_factor = float(data['damage_shield_share_factor'])
        loaded.outlier_cap_share = float(data['outlier_stat']['cap_when_share_above'])
        loaded.manual_adjustments = {int(entry['entry']): tuple((int(stat), int(delta))
                                                                for stat, delta in entry['add'].items())
                                     for entry in data['manual_adjustments']}
        system = data['system_sources']
        loaded.raid_gear_entries = load_raid_gear(REPOSITORY_ROOT / system['raid_gear_list'])
        loaded.system_max_quality = int(system['max_quality'])
        loaded.system_family_markers = tuple(system['family_markers'])
        loaded.system_name_pattern = re.compile('|'.join(re.escape(marker) for marker in system['name_markers']))
        loaded.spell_power_first_slots = frozenset(
            int(slot) for slot in data['outlier_stat']['spell_power_first_slots'])
        return loaded

    def for_item(self, item):
        overrides = self.slot_stat_weights.get(slot_group(item.inventory_type))
        if not overrides:
            return self
        cached = self._slot_variants.get(slot_group(item.inventory_type))
        if cached is None:
            cached = dataclasses.replace(self, stats={**self.stats, **overrides})
            self._slot_variants[slot_group(item.inventory_type)] = cached
        return cached

    def is_pvp_copy(self, item):
        if not self.pvp_copy_marker:
            return False
        named = bool(self.pvp_copy_prefix) and item.name.startswith(self.pvp_copy_prefix)
        return named or self.pvp_copy_marker in family(item)

    def copy_own_stats(self):
        return self.pvp_copy_own_stats or frozenset(self.bonus_types(self.pvp_copy_marker))

    def bonus_types(self, family_name):
        return {stat for marker, stats in self.bonus_stats.items() if marker in family_name for stat in stats}

    def window(self, rule, item_level):
        low, high = self.windows['dungeon' if rule == 'dungeon' else 'raid']
        return low * item_level, high * item_level

    def in_scope(self, item):
        if not self.min_required_level <= item.required_level <= self.max_required_level:
            return False
        if item.inventory_type in self.excluded_inventory_types:
            return False
        if self.excluded_name_pattern and self.excluded_name_pattern.search(item.name):
            return False
        if any(marker in family(item) for marker in self.name_filter_exempt_families):
            return True
        return item.item_level < self.excluded_names_min_item_level or item.name not in self.excluded_names

    def calibrates(self, item):
        return not self.is_pvp_copy(item) and not any(
            marker in family(item) for marker in self.calibration_excluded_families)

    def proc_share(self, damage_procs, stat_count, shields=()):
        if not damage_procs and not shields:
            return 0.0
        even_split = 1.0 / (stat_count + 1)
        shares = [self.damage_proc_overrides.get(spell, even_split) for spell in damage_procs]
        shares += [self.damage_proc_overrides.get(spell, even_split * self.damage_shield_share_factor)
                   for spell in shields]
        return max(shares)


STAT_PROC_OVERRIDE_KEYS = ('ppm', 'chance_factor', 'uptime', 'factor', 'points', 'ascension_attack_power')


def stat_proc_overrides(entries):
    overrides = {}
    for entry in entries:
        values = {key: float(entry[key]) for key in STAT_PROC_OVERRIDE_KEYS if key in entry}
        for spell in entry['spells']:
            overrides[int(spell)] = values
    return overrides


def load_names(path):
    if not Path(path).is_file():
        return frozenset()
    return frozenset(line for line in Path(path).read_text(encoding='utf-8').splitlines() if line)


def stock_items(path):
    with Path(path).open(encoding='utf-8') as handle:
        for line in handle:
            match = STOCK_ROW.match(line)
            if not match:
                continue
            fields = match.group(3).split(',')
            name = re.sub(r'\\(.)', r'\1', match.group(2))
            yield int(match.group(1)), name, int(fields[10]), int(fields[11])


def expansion_names(items):
    vanilla = set()
    expansion = set()
    for entry, name, item_level, required_level in items:
        modern = item_level > VANILLA_MAX_ITEM_LEVEL or required_level > VANILLA_MAX_REQUIRED_LEVEL
        if entry < VANILLA_LAST_ENTRY and not modern:
            vanilla.add(name)
        elif entry >= EXPANSION_FIRST_ENTRY or modern:
            expansion.add(name)
    return sorted(expansion - vanilla)


def combine(stats, extra=()):
    totals = {}
    for stat, value in tuple(stats) + tuple(extra):
        totals[stat] = totals.get(stat, 0) + value
    return tuple(totals.items())


def spend(stats, weights, extra=()):
    exponent = weights.exponent
    return sum((weights.stats[stat] * value) ** exponent
               for stat, value in combine(stats, extra)) ** (1.0 / exponent)


def cost(stats, weights, extra=()):
    combined = combine(stats, extra)
    positive = [(stat, value) for stat, value in combined if value > 0 and stat not in weights.linear_stats]
    linear = sum(weights.stats[stat] * value for stat, value in combined if value > 0 and stat in weights.linear_stats)
    credit = sum(weights.stats[stat] * -value for stat, value in combined if value < 0)
    return spend(positive, weights) + linear - credit


def split_negative(stats):
    return (tuple((stat, value) for stat, value in stats if value > 0),
            tuple((stat, value) for stat, value in stats if value < 0))


def ratio_error(original, candidate, weights):
    original_costs = [weights.stats[stat] * value for stat, value in original]
    candidate_costs = [weights.stats[stat] * value for stat, value in candidate]
    original_total = sum(original_costs)
    candidate_total = sum(candidate_costs)
    return 0.5 * sum(abs(new / candidate_total - old / original_total)
                     for old, new in zip(original_costs, candidate_costs))


class ScaledCurve:
    def __init__(self, base, factor):
        self.base = base
        self.factor = factor

    def at(self, level):
        return self.base.at(level) * self.factor

    def level_for(self, budget):
        return self.base.level_for(budget / self.factor)


class BudgetCurve:
    def __init__(self, raw, window):
        self.levels = sorted(raw)
        self.values = []
        previous = -math.inf
        for level in self.levels:
            neighbours = [other for other in self.levels if abs(other - level) <= window]
            value = self._local_fit(neighbours, raw, level)
            value = max(value, previous + 1e-6)
            self.values.append(value)
            previous = value
        self.first = self.levels[0]

    @staticmethod
    def _local_fit(levels, raw, level):
        count = len(levels)
        mean_x = sum(levels) / count
        mean_y = sum(raw[other] for other in levels) / count
        spread = sum((other - mean_x) ** 2 for other in levels)
        if spread == 0:
            return mean_y
        slope = sum((other - mean_x) * (raw[other] - mean_y) for other in levels) / spread
        return mean_y + slope * (level - mean_x)

    def at(self, level):
        position = min(max(level - self.first, 0.0), len(self.values) - 1.0)
        lower = int(math.floor(position))
        upper = min(lower + 1, len(self.values) - 1)
        share = position - lower
        return self.values[lower] + (self.values[upper] - self.values[lower]) * share

    def level_for(self, budget):
        if budget <= self.values[0]:
            return float(self.first)
        if budget >= self.values[-1]:
            return float(self.first + len(self.values) - 1)
        upper = bisect.bisect_left(self.values, budget)
        lower = upper - 1
        share = (budget - self.values[lower]) / (self.values[upper] - self.values[lower])
        return self.first + lower + share


def slot_group(inventory_type):
    return SLOT_GROUPS.get(inventory_type)


def family(item):
    match = FAMILY_TAG.match(item.description)
    if not match:
        return BASE_FAMILY
    tag = COLOR_CODE.sub('', match.group(1)).strip()
    return re.sub(r'\d+', 'N', tag) or BASE_FAMILY


def weapon_bonus_applies(item, weights):
    if item.item_class != ITEM_CLASS_WEAPON:
        return False
    slot = item.inventory_type in weights.weapon_bonus_inventory_types
    return slot or item.subclass in weights.weapon_bonus_subclasses


def bonus_for(item, weights):
    bonus = weights.bonus_types(family(item))
    if weights.is_pvp_copy(item):
        bonus.update(weights.bonus_types(weights.pvp_copy_marker))
    if weapon_bonus_applies(item, weights):
        bonus.update(weights.weapon_bonus_stats)
    return bonus


def budgeted_stats(item, weights):
    bonus = bonus_for(item, weights)
    return tuple((stat, value) for stat, value in item.stats if stat not in bonus)


def calibration_group(item, weights):
    name = family(item)
    for marker, group in weights.calibration_groups:
        if marker in name:
            return group
    return weights.default_calibration_group


def classify(sources, map_types):
    kinds = {map_types.get(map_id) for map_id, _, _ in sources}
    if MAP_TYPE_RAID in kinds:
        return 'raid'
    if MAP_TYPE_DUNGEON in kinds:
        return 'dungeon'
    return 'other'


def rule_for(item, sources, map_types, weights):
    for marker, forced in weights.rule_overrides:
        if marker in family(item):
            return forced
    rule = classify(sources, map_types)
    if rule != 'other':
        return rule
    name = family(item)
    for marker, family_rule in weights.family_rules:
        if marker in name:
            return family_rule
    return 'other'


def skip_reason(item, weights, curves):
    if item.quality not in QUALITY_COLUMNS:
        return 'legendary' if item.quality == 5 else 'quality'
    if slot_group(item.inventory_type) is None:
        return 'slot'
    if family(item) in weights.excluded_families:
        return 'excluded_family'
    if item.random_property or item.random_suffix:
        return 'random_stats'
    if item.scaling_distribution:
        return 'scaling_distribution'
    stats = budgeted_stats(item, weights)
    if weights.is_pvp_copy(item):
        stats = tuple((stat, value) for stat, value in stats if stat not in weights.copy_own_stats())
    if not any(value > 0 for _, value in stats):
        return 'no_stats'
    if any(stat not in weights.stats for stat, _ in stats):
        return 'unknown_stat'
    curve = curve_for(item, curves)
    if curve is None:
        return 'no_budget'
    if item.item_level >= curve.levels[-1]:
        return 'beyond_budget_table'
    return None


def curve_for(item, curves, group=None):
    key = (QUALITY_COLUMNS.get(item.quality), slot_group(item.inventory_type))
    return curves.get((group,) + key) or curves.get(key)


def equip_effects(item):
    return tuple(spell for spell in item.equip_spells if spell not in POWER_MARKER_SPELLS)


def flags_for(item, weights):
    flags = []
    if any(item.sockets):
        flags.append('sockets')
    if equip_effects(item):
        flags.append('equip_effects')
    if item.proc_spells:
        flags.append('proc_spells')
    if item.use_spells:
        flags.append('on_use')
    if item.item_set:
        flags.append('item_set')
    if weapon_bonus_applies(item, weights) and any(stat in SPELL_POWER_STATS for stat, _ in item.stats):
        flags.append('caster_weapon_spell_power')
    return flags


def round_half_up(value):
    return int(math.floor(value + 0.5))


def rounding_scales(values, low, high):
    breakpoints = set()
    for value in values:
        first = math.ceil(low * value - 0.5)
        last = math.floor(high * value - 0.5)
        breakpoints.update((step + 0.5) / value for step in range(first, last + 1))
    if len(breakpoints) > MAX_SCALES:
        return [low + (high - low) * step / MAX_SCALES for step in range(MAX_SCALES + 1)]
    edges = [low] + sorted(point for point in breakpoints if low < point < high) + [high]
    return edges + [(left + right) / 2.0 for left, right in zip(edges, edges[1:])]


def candidate_values(values, ideal, low, high):
    candidates = {tuple(max(1, round_half_up(scale * value)) for value in values)
                  for scale in rounding_scales(values, low, high)}
    if len(values) <= MAX_COMBINATION_STATS:
        choices = [sorted({max(1, math.floor(ideal * value)), max(1, math.ceil(ideal * value))})
                   for value in values]
        candidates.update(itertools.product(*choices))
    return candidates


def solve_scale(stats, extra, target, weights):
    current = cost(stats, weights, extra)
    if not extra:
        return target / current
    if cost((), weights, extra) >= target:
        return 0.0
    low, high = 0.0, max(1.0, target / max(current, 1e-9))
    while cost([(stat, value * high) for stat, value in stats], weights, extra) < target:
        high *= 2.0
    for _ in range(60):
        middle = (low + high) / 2.0
        if cost([(stat, value * middle) for stat, value in stats], weights, extra) < target:
            low = middle
        else:
            high = middle
    return high


def merge_stats(item, budgeted, replacement):
    new_values = dict(zip(budgeted, replacement))
    return tuple(new_values.get((stat, value), (stat, value)) for stat, value in item.stats)


def budget_cost(item, stats, weights, extra=()):
    bonus = bonus_for(item, weights)
    budgeted = [(stat, value) for stat, value in stats if stat not in bonus]
    return cost(budgeted, weights, extra) if budgeted or extra else 0.0


def ladder_key(item, weights):
    return item.name, item.inventory_type, tuple(sorted(stat for stat, _ in budgeted_stats(item, weights)))


def raise_to(item, result, floor, curve, weights):
    budgeted, negative = split_negative(budgeted_stats(item, weights))
    types = [stat for stat, _ in budgeted]
    values = [value for _, value in budgeted]
    low = solve_scale(budgeted, negative, floor, weights)
    best = None
    for candidate in candidate_values(values, low, low, low * LADDER_HEADROOM):
        stats = tuple(zip(types, candidate))
        total = cost(stats, weights, negative)
        if total + 1e-9 < floor:
            continue
        key = (total, ratio_error(budgeted, stats, weights))
        if best is None or key < best[0]:
            best = (key, stats)
    if best is None:
        result.flags.append('ladder_unresolved')
        return
    (_, error), stats = best
    result.stats = merge_stats(item, budgeted, stats)
    total = cost(stats, weights, negative + tuple(result.proc_stats))
    result.after = curve.level_for(total / (1.0 - result.proc_share))
    result.ratio_error = error
    result.status = 'unchanged' if result.stats == item.stats else 'rebalanced'
    result.flags.append('ladder_raised')


def difficulty_rank(item):
    match = FAMILY_TAG.match(item.description)
    if not match:
        return 0
    tag = COLOR_CODE.sub('', match.group(1)).strip()
    keystone = KEYSTONE_TAG.fullmatch(tag)
    if keystone:
        return DIFFICULTY_RANKS['Mythic'] + int(keystone.group(1))
    return max((rank for marker, rank in DIFFICULTY_RANKS.items() if marker in tag), default=0)


def stub_stats(item, weights):
    values = [value for stat, value in budgeted_stats(item, weights) if stat not in weights.copy_own_stats()]
    return len(values) >= 2 and max(values) <= STUB_STAT_VALUE


def follow_base_ratios(items, weights):
    ladders = {}
    for item in items:
        budgeted = budgeted_stats(item, weights)
        if not weights.is_pvp_copy(item) and budgeted and all(stat in weights.stats for stat, _ in budgeted):
            ladders.setdefault(ladder_key(item, weights), []).append(item)
    changed = {}
    for ladder in ladders.values():
        ladder.sort(key=lambda item: (item.item_level, difficulty_rank(item), item.quality, item.entry))
        base = next((item for item in ladder if not stub_stats(item, weights)), ladder[0])
        base_budgeted, _ = split_negative(budgeted_stats(base, weights))
        base_cost = cost(base_budgeted, weights)
        if not base_cost:
            continue
        template = dict(base_budgeted)
        for item in ladder:
            if item is base:
                continue
            own, _ = split_negative(budgeted_stats(item, weights))
            scale = cost(own, weights) / base_cost
            values = {stat: max(1, int(math.floor(template[stat] * scale + 0.5))) for stat, _ in own}
            stats = tuple((stat, values.get(stat, value)) for stat, value in item.stats)
            if stats != item.stats:
                changed[item.entry] = dataclasses.replace(item, stats=stats, ratio_from=base.entry,
                                                          export_stats=item.stats)
    stub_templates(items, ladders, changed, weights)
    return [changed.get(item.entry, item) for item in items]


def stub_templates(items, ladders, changed, weights):
    own = weights.copy_own_stats()
    real = {}
    for item in items:
        if not weights.is_pvp_copy(item) and not stub_stats(item, weights) and budgeted_stats(item, weights):
            real.setdefault((base_name(item, weights), item.inventory_type, item.item_level), []).append(item)
    for ladder in ladders.values():
        if not all(stub_stats(item, weights) for item in ladder):
            continue
        for item in ladder:
            name = base_name(item, weights)
            sources = (real.get((REPLICA_PREFIX + name, item.inventory_type, item.item_level), [])
                       + real.get((name, item.inventory_type, item.item_level), []))
            if not sources:
                continue
            values = {}
            for source in sources:
                for stat, value in budgeted_stats(source, weights):
                    if stat not in own:
                        values.setdefault(stat, value)
            stats = tuple((stat, values.get(stat, value) if stat not in own else value)
                          for stat, value in item.stats)
            if stats != item.stats:
                changed[item.entry] = dataclasses.replace(item, stats=stats, ratio_from=sources[0].entry,
                                                          export_stats=item.stats)


def caster_group(item):
    if item.item_class != ITEM_CLASS_WEAPON:
        return None
    if item.inventory_type == INVENTORY_MAIN_HAND:
        return 'main_hand'
    if item.inventory_type == INVENTORY_TWO_HAND and item.subclass == WEAPON_STAFF:
        return 'staff'
    return None


def caster_table_value(item, weights):
    table = weights.caster_spell_power_tables.get(caster_group(item))
    if not table or item.item_level < weights.caster_spell_power_min_level or item.item_level not in table:
        return None
    return table[item.item_level] * weights.quality_budget.get(QUALITY_COLUMNS.get(item.quality), 1.0)


def normalize_caster_spell_power(items, weights):
    normalized = []
    for item in items:
        base = caster_table_value(item, weights)
        current = dict(item.stats).get(SPELL_POWER_STAT, 0)
        if base is None or current <= 0:
            normalized.append(item)
            continue
        bonus = weights.caster_spell_power_bonus.get(base_name(item, weights), 0.0)
        value = int(math.floor(base * (1.0 + bonus) + 0.5))
        if value == current:
            normalized.append(item)
            continue
        stats = tuple((stat, value if stat == SPELL_POWER_STAT else amount) for stat, amount in item.stats)
        normalized.append(dataclasses.replace(item, stats=stats, export_stats=item.export_stats or item.stats))
    return normalized


def fix_ladders(pairs, curves, weights):
    ladders = {}
    for item, result in pairs:
        if result.status in ('rebalanced', 'unchanged'):
            ladders.setdefault(ladder_key(item, weights), []).append((item, result))
    raised = 0
    for ladder in ladders.values():
        ladder.sort(key=lambda pair: (pair[0].item_level, difficulty_rank(pair[0]), pair[0].quality, pair[0].entry))
        for (lower, lower_result), (higher, higher_result) in zip(ladder, ladder[1:]):
            if (higher.item_level, difficulty_rank(higher)) <= (lower.item_level, difficulty_rank(lower)):
                continue
            higher_weights = weights.for_item(higher)
            lower_weights = weights.for_item(lower)
            if budget_cost(higher, higher.stats, higher_weights) < budget_cost(lower, lower.stats, lower_weights):
                continue
            floor = budget_cost(lower, lower_result.stats, lower_weights)
            if budget_cost(higher, higher_result.stats, higher_weights) >= floor:
                continue
            raise_to(higher, higher_result, floor, curve_for(higher, curves, calibration_group(higher, weights)),
                     higher_weights)
            raised += 'ladder_raised' in higher_result.flags
    return raised


def outlier_stat(item, rule, curve, weights, scale, extra):
    budgeted, negative = split_negative(budgeted_stats(item, weights))
    if len(budgeted) < 2:
        return None
    fixed = tuple(extra) + negative
    current = cost(budgeted, weights, fixed) / scale
    _, high = weights.window(rule, item.item_level)
    spell_power = [stat for stat, _ in budgeted if stat in SPELL_POWER_STATS]
    above_window = curve.level_for(current) > item.item_level + high
    if (spell_power and above_window and item.item_class == ITEM_CLASS_WEAPON
            and item.inventory_type in weights.spell_power_first_slots):
        stat = spell_power[0]
    elif current >= (1.0 + weights.outlier_over_budget) * curve.at(item.item_level):
        stat = max(budgeted, key=lambda entry: weights.stats[entry[0]] * entry[1])[0]
    else:
        return None
    others = tuple(entry for entry in budgeted if entry[0] != stat)
    if cost(others, weights, fixed) / scale > curve.at(item.item_level + high):
        return None
    return stat


def capped_outlier(item, rule, curve, weights, scale, extra):
    budgeted, negative = split_negative(budgeted_stats(item, weights))
    if len(budgeted) < 2:
        return None
    current = cost(budgeted, weights, tuple(extra) + negative) / scale
    if current < (1.0 + weights.outlier_over_budget) * curve.at(item.item_level):
        return None
    worth = {stat: weights.stats[stat] * value for stat, value in budgeted}
    dominant = max(worth, key=worth.get)
    if worth[dominant] < weights.outlier_cap_share * sum(worth.values()):
        return None
    second = max(value for stat, value in worth.items() if stat != dominant)
    capped = max(1, round_half_up(second / weights.stats[dominant]))
    stats = tuple((stat, capped if stat == dominant and value > 0 else value) for stat, value in item.stats)
    return dataclasses.replace(item, stats=stats)


def rebalance(item, rule, curves, weights, group=None, damage_procs=(), stat_procs=(), fixed=(), damage_shields=(),
              budget_factor=1.0):
    general = weights
    weights = weights.for_item(item)
    share = weights.proc_share(damage_procs, len({stat for stat, _ in budgeted_stats(item, weights)}), damage_shields)
    flags = flags_for(item, weights)
    if damage_procs:
        flags.append('damage_proc')
    if damage_shields:
        flags.append('damage_shield')
    if stat_procs:
        flags.append('stat_proc')
    if any(proc.uptime is None for proc in stat_procs):
        flags.append('stat_proc_unpriced')
    extra = combine(general_priced(proc_equivalents(stat_procs, weights), item, general, weights), fixed)
    reason = skip_reason(item, weights, curves)
    if reason:
        return Result('skipped:' + reason, item.stats, flags=flags, damage_procs=damage_procs, proc_share=share,
                      proc_stats=extra, fixed_stats=tuple(fixed))
    curve = curve_for(item, curves, group)
    if budget_factor != 1.0:
        curve = ScaledCurve(curve, budget_factor)
    movable = outlier_stat(item, rule, curve, weights, 1.0 - share, extra)
    result = None
    if movable is not None:
        result = fit(item, rule, curve, weights, 1.0 - share, flags + ['outlier_stat'], extra, movable)
        original = dict(item.stats).get(movable, 0)
        if result.status == 'no_fit' or (original > 1 and dict(result.stats).get(movable) == 1):
            result = None
    if result is None:
        capped = capped_outlier(item, rule, curve, weights, 1.0 - share, extra)
        if capped is not None:
            before = fit(item, rule, curve, weights, 1.0 - share, [], extra).before
            result = fit(capped, rule, curve, weights, 1.0 - share, flags + ['outlier_cap'], extra)
            if result.status == 'no_fit':
                result = None
            else:
                result.before = before
                result.status = 'unchanged' if result.stats == item.stats else 'rebalanced'
    if result is None:
        result = fit(item, rule, curve, weights, 1.0 - share, flags, extra)
    result.damage_procs = damage_procs
    result.proc_share = share
    result.proc_stats = extra
    result.fixed_stats = tuple(fixed)
    if (stat_procs or fixed) and result.status == 'rebalanced':
        apply_proc_floor(item, result, curve, weights)
    elif result.status == 'no_fit' \
            and any(stat and stat in (weights.on_use_stat, weights.proc_debuff_stat) for stat, _ in extra) \
            and effects_squeeze_stats(item, rule, curve, weights, share, extra):
        apply_proc_floor(item, result, curve, weights, forced=True)
    if item.name in weights.proc_cut_names:
        apply_proc_cut(item, result, curve, weights)
    return result


def general_priced(stats, item, general, weights):
    passive_only = general.slot_passive_only_stats.get(slot_group(item.inventory_type), ())
    return tuple((stat, value * general.stats[stat] / weights.stats[stat])
                 if stat in passive_only and weights.stats.get(stat) else (stat, value) for stat, value in stats)


def apply_proc_cut(item, result, curve, weights):
    original, negative = split_negative(budgeted_stats(item, weights))
    if not original:
        return
    keep = 1.0 - weights.proc_cut_first - weights.proc_cut_per_extra * (len(original) - 1)
    target = keep * cost(original, weights, negative)
    types = [stat for stat, _ in original]
    values = [value for _, value in original]
    ideal = solve_scale(original, negative, target, weights)
    scored = []
    for candidate in candidate_values(values, ideal, ideal * 0.6, ideal * 1.4):
        stats = tuple(zip(types, candidate))
        scored.append((abs(cost(stats, weights, negative) - target), ratio_error(original, stats, weights), stats))
    inside = [entry for entry in scored if entry[0] <= weights.proc_cut_variance * target]
    kept_ratio = [entry for entry in scored if entry[1] <= weights.proc_cut_ratio_limit]
    both = [entry for entry in inside if entry[1] <= weights.proc_cut_ratio_limit]
    if both:
        scored = both
    elif kept_ratio:
        scored = [min(kept_ratio)]
    else:
        scored = inside or [min(scored)]
    best_ratio = min(entry[1] for entry in scored)
    eligible = [entry for entry in scored if entry[1] <= best_ratio + weights.ratio_tolerance]
    _, error, stats = min(eligible, key=lambda entry: (entry[0], entry[1]))
    result.stats = merge_stats(item, original, stats)
    result.status = 'unchanged' if result.stats == item.stats else 'rebalanced'
    result.after = curve.level_for(cost(stats, weights, negative + tuple(result.proc_stats))
                                   / (1.0 - result.proc_share))
    result.ratio_error = error
    result.flags.append('proc_cut')


def effects_squeeze_stats(item, rule, curve, weights, share, extra):
    if not extra or share >= 1.0:
        return False
    _, high = weights.window(rule, item.item_level)
    room = curve.at(item.item_level + high) * (1.0 - share) - cost((), weights, extra)
    original, _ = split_negative(budgeted_stats(item, weights))
    without_effects = min(cost(original, weights), curve.at(item.item_level) * (1.0 - share))
    return room < weights.proc_floor_cut * without_effects


def apply_proc_floor(item, result, curve, weights, forced=False):
    original, negative = split_negative(budgeted_stats(item, weights))
    bonus = bonus_for(item, weights)
    current, _ = split_negative(tuple(stat for stat in result.stats if stat[0] not in bonus))
    budget = curve.at(item.item_level)
    without_proc = min(cost(original, weights), budget * (1.0 - result.proc_share))
    if not forced and cost(current, weights) >= weights.proc_floor_cut * without_proc:
        return
    low, high = (share * budget for share in weights.proc_floor_shares)
    target = (low + high) / 2.0
    types = [stat for stat, _ in original]
    values = [value for _, value in original]
    scale_low = solve_scale(original, negative, low, weights) * 0.98
    scale_high = solve_scale(original, negative, high, weights) * 1.02
    ideal = solve_scale(original, negative, target, weights)
    scored = []
    for candidate in candidate_values(values, ideal, scale_low, scale_high):
        stats = tuple(zip(types, candidate))
        total = cost(stats, weights, negative)
        if low * (1.0 - 1e-9) <= total <= high * (1.0 + 1e-9):
            scored.append((abs(total - target), ratio_error(original, stats, weights), stats))
    if not scored:
        return
    best_ratio = min(entry[1] for entry in scored)
    eligible = [entry for entry in scored if entry[1] <= best_ratio + weights.ratio_tolerance]
    _, error, stats = min(eligible, key=lambda entry: (entry[0], entry[1]))
    result.stats = merge_stats(item, original, stats)
    result.status = 'unchanged' if result.stats == item.stats else 'rebalanced'
    result.after = curve.level_for(cost(stats, weights, negative + tuple(result.proc_stats))
                                   / (1.0 - result.proc_share))
    result.ratio_error = error
    result.flags.append('proc_floor')


def fit(item, rule, curve, weights, scale, flags, extra=(), movable=None):
    budgeted, negative = split_negative(budgeted_stats(item, weights))
    extra = tuple(extra) + negative
    current = cost(budgeted, weights, extra) / scale
    if movable is not None:
        extra += tuple(stat for stat in budgeted if stat[0] != movable)
        budgeted = tuple(stat for stat in budgeted if stat[0] == movable)
    before = curve.level_for(current)
    low, high = weights.window(rule, item.item_level)
    if low <= before - item.item_level <= high:
        return Result('unchanged', item.stats, before, before, 0.0, flags)
    types = [stat for stat, _ in budgeted]
    values = [value for _, value in budgeted]
    scale_low = solve_scale(budgeted, extra, curve.at(item.item_level + low) * scale, weights) * 0.98
    scale_high = solve_scale(budgeted, extra, curve.at(item.item_level + high) * scale, weights) * 1.02
    ideal = solve_scale(budgeted, extra, curve.at(item.item_level) * scale, weights)
    lowest = curve.at(item.item_level + low) * (1.0 - 1e-9)
    highest = curve.at(item.item_level + high) * (1.0 + 1e-9)
    scored = []
    below = []
    for candidate in candidate_values(values, ideal, scale_low, scale_high):
        stats = tuple(zip(types, candidate))
        total = cost(stats, weights, extra) / scale
        if total > highest:
            continue
        level = curve.level_for(total)
        entry = (abs(level - item.item_level), ratio_error(budgeted, stats, weights), level, stats)
        if total >= lowest:
            scored.append(entry)
        else:
            below.append(entry)
    if not scored and below:
        flags.append('below_window')
        scored = [max(below, key=lambda entry: (entry[2], -entry[1]))]
    if not scored:
        return Result('no_fit', item.stats, before, before, 0.0, flags)
    best_ratio = min(entry[1] for entry in scored)
    eligible = [entry for entry in scored if entry[1] <= best_ratio + weights.ratio_tolerance]
    chosen = min(eligible, key=lambda entry: (entry[0], entry[1]))
    _, error, after, stats = chosen
    merged = merge_stats(item, budgeted, stats)
    status = 'unchanged' if merged == item.stats else 'rebalanced'
    return Result(status, merged, before, after, error, flags)


def read_dbc(path):
    data = Path(path).read_bytes()
    magic, records, fields, size, _ = struct.unpack_from('<4s4I', data, 0)
    if magic != b'WDBC':
        raise ValueError('%s is not a WDBC file' % path)
    return records, fields, size, data[20:20 + records * size]


def dbc_rows(path):
    _, _, size, body = read_dbc(path)
    return struct.iter_unpack('<%dI' % (size // 4), body)


def load_rand_prop_points(path):
    points = {}
    for row in dbc_rows(path):
        for column_index, column in enumerate(RAND_PROP_COLUMNS):
            for group in range(5):
                points.setdefault((column, group), {})[row[0]] = row[1 + column_index * 5 + group]
    return points


def load_map_types(path):
    return {row[0]: row[2] for row in dbc_rows(path)}


def build_curves(points, weights):
    curves = {}
    for column in QUALITY_COLUMNS.values():
        full = points.get((column, FULL_BUDGET_GROUP))
        if not full:
            continue
        for slot, modifier in weights.slot_modifiers.items():
            if weights.budget_from_item_level:
                quality = weights.quality_budget.get(column, 1.0)
                raw = {level: float(level) * modifier * quality for level in full}
            else:
                raw = {level: float(value) * modifier for level, value in full.items()}
            curves[(column, slot)] = BudgetCurve(raw, weights.smoothing_window)
    return curves


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0


def windowed_medians(samples, window, min_samples):
    samples.sort()
    levels = [level for level, _ in samples]
    medians = {}
    for level in range(levels[0], levels[-1] + 1):
        first = bisect.bisect_left(levels, level - window)
        last = bisect.bisect_right(levels, level + window)
        if last - first >= min_samples:
            medians[level] = round(median([ratio for _, ratio in samples[first:last]]), 4)
    return medians


def calibrate(items, curves, weights):
    samples = {}
    for item in items:
        if skip_reason(item, weights, curves):
            continue
        item_weights = weights.for_item(item)
        ratio = cost(budgeted_stats(item, item_weights), item_weights) / curve_for(item, curves).at(item.item_level)
        group = calibration_group(item, weights)
        column = QUALITY_COLUMNS[item.quality]
        for slot in (slot_group(item.inventory_type), ANY):
            samples.setdefault('|'.join((group, column, slot)), []).append((item.item_level, ratio))
    calibrated = {}
    for key, values in sorted(samples.items()):
        medians = windowed_medians(values, weights.calibration_window, weights.calibration_min_samples)
        if medians:
            calibrated[key] = {'items': len(values), 'scales': medians}
    return calibrated


def nearest_scale(scales, level):
    if level in scales:
        return scales[level]
    nearest = min(scales, key=lambda known: (abs(known - level), known))
    return scales[nearest]


def target_curves(curves, calibrated, weights):
    loaded = {key: {int(level): float(scale) for level, scale in entry['scales'].items()}
              for key, entry in calibrated.items()}
    groups = {key.split('|')[0] for key in loaded}
    targets = {}
    for group in groups:
        for (column, slot), curve in curves.items():
            scales = loaded.get('|'.join((group, column, ANY)))
            if not weights.slot_modifiers_fixed:
                scales = loaded.get('|'.join((group, column, slot))) or scales
            if not scales:
                continue
            raw = {}
            previous = 0.0
            for level in curve.levels:
                previous = max(curve.at(level) * nearest_scale(scales, level),
                               previous * (1.0 + weights.minimum_budget_growth))
                raw[level] = previous
            targets[(group, column, slot)] = BudgetCurve(raw, 0)
    return targets


def save_scales(path, calibrated):
    Path(path).write_text(json.dumps(calibrated, indent=1) + '\n', encoding='utf-8', newline='\n')


def load_scales(path):
    if not path or not Path(path).is_file():
        return {}
    return json.loads(Path(path).read_text(encoding='utf-8'))


def load_spell_texts(path, wanted):
    texts = {}
    if not wanted or not Path(path).is_file():
        return texts
    data = Path(path).read_bytes()
    _, records, _, size, string_size = struct.unpack_from('<4s4I', data, 0)
    if size != SPELL_RECORD_BYTES:
        return texts
    strings = 20 + records * size

    def string_at(offset):
        start = strings + offset
        return data[start:data.index(b'\0', start)].decode('utf-8', 'replace')

    for record in range(records):
        base = 20 + record * size
        spell = struct.unpack_from('<I', data, base)[0]
        if spell in wanted:
            name_offset = struct.unpack_from('<I', data, base + SPELL_NAME_OFFSET)[0]
            text_offset = struct.unpack_from('<I', data, base + SPELL_DESCRIPTION_OFFSET)[0]
            texts[spell] = (string_at(name_offset), ' '.join(string_at(text_offset).split()))
    return texts


class SpellEffects:
    def __init__(self, path):
        self.data = Path(path).read_bytes() if path and Path(path).is_file() else b''
        self.offsets = {}
        self.strings = 0
        if len(self.data) < 20:
            return
        _, records, _, size, _ = struct.unpack_from('<4s4I', self.data, 0)
        if size != SPELL_RECORD_BYTES:
            return
        self.strings = 20 + records * size
        for record in range(records):
            base = 20 + record * size
            self.offsets[struct.unpack_from('<I', self.data, base)[0]] = base

    def effects(self, spell):
        base = self.offsets.get(spell)
        if base is None:
            return ()
        return tuple(zip(struct.unpack_from('<3I', self.data, base + SPELL_EFFECT_OFFSET),
                         struct.unpack_from('<3I', self.data, base + SPELL_AURA_OFFSET),
                         struct.unpack_from('<3I', self.data, base + SPELL_TRIGGER_OFFSET)))

    def proc_chance(self, spell):
        base = self.offsets.get(spell)
        return 0 if base is None else struct.unpack_from('<I', self.data, base + SPELL_PROC_CHANCE_OFFSET)[0]

    def duration_index(self, spell):
        base = self.offsets.get(spell)
        return 0 if base is None else struct.unpack_from('<I', self.data, base + SPELL_DURATION_INDEX_OFFSET)[0]

    def amounts(self, spell):
        base = self.offsets.get(spell)
        if base is None:
            return ()
        sides = struct.unpack_from('<3i', self.data, base + SPELL_DIE_SIDES_OFFSET)
        points = struct.unpack_from('<3i', self.data, base + SPELL_BASE_POINTS_OFFSET)
        misc = struct.unpack_from('<3i', self.data, base + SPELL_MISC_VALUE_OFFSET)
        targets = struct.unpack_from('<3I', self.data, base + SPELL_TARGET_A_OFFSET)
        return tuple((value + (side + 1) / 2.0 if side > 0 else float(value), other, target)
                     for value, side, other, target in zip(points, sides, misc, targets))

    def description(self, spell):
        base = self.offsets.get(spell)
        if base is None:
            return ''
        start = self.strings + struct.unpack_from('<I', self.data, base + SPELL_DESCRIPTION_OFFSET)[0]
        end = self.data.find(b'\0', start)
        return self.data[start:end].decode('utf-8', 'replace') if end >= start else ''

    def recovery(self, spell):
        base = self.offsets.get(spell)
        return 0 if base is None else max(struct.unpack_from('<2I', self.data, base + SPELL_RECOVERY_OFFSET))

    def amplitudes(self, spell):
        base = self.offsets.get(spell)
        return (0, 0, 0) if base is None else struct.unpack_from('<3I', self.data, base + SPELL_AMPLITUDE_OFFSET)

    def stacks(self, spell):
        base = self.offsets.get(spell)
        return 0 if base is None else struct.unpack_from('<I', self.data, base + SPELL_STACK_OFFSET)[0]

    def created_items(self):
        created = set()
        for base in self.offsets.values():
            effects = struct.unpack_from('<3I', self.data, base + SPELL_EFFECT_OFFSET)
            items = struct.unpack_from('<3I', self.data, base + SPELL_ITEM_TYPE_OFFSET)
            created.update(item for effect, item in zip(effects, items) if effect in CREATE_ITEM_EFFECTS and item)
        return created


def load_durations(path):
    if not Path(path).is_file():
        return {}
    return {row[0]: struct.unpack('<i', struct.pack('<I', row[1]))[0] for row in dbc_rows(path)}


def rating_stats(mask, amount):
    stats = []
    for bits, combined, separate in RATING_GROUPS:
        present = [bit for bit in bits if mask & (1 << bit)]
        if not present:
            continue
        if len(present) > 1 or not separate:
            stats.append((combined, amount))
        else:
            stats.extend((separate[bits.index(bit)], amount) for bit in present)
    return stats


def aura_stats(spells, spell, others_mana_factor=1.0, others_factor=1.0, single_school_factor=1.0, hostile=False,
               single_stat_auras=SINGLE_STAT_AURAS):
    stats = []
    spell_power = 0.0
    for (effect, aura, _), (amount, misc, target) in zip(spells.effects(spell), spells.amounts(spell)):
        if effect != EFFECT_APPLY_AURA or amount == 0 or not target or (target in FRIENDLY_TARGETS) == hostile:
            continue
        if target in OTHERS_ONLY_TARGETS:
            amount *= others_mana_factor if aura == AURA_MOD_POWER_REGEN else others_factor
        if aura == AURA_MOD_DAMAGE_DONE and bin(misc & MAGIC_SCHOOLS).count('1') == 1:
            amount *= single_school_factor
        if aura in SPELL_POWER_AURAS and amount < 0:
            stats.append((45, amount))
            continue
        if aura == AURA_MOD_STAT:
            targets = STAT_AURA_STATS.values() if misc == ALL_STATS else [STAT_AURA_STATS.get(misc)]
            stats.extend((stat, amount) for stat in targets if stat is not None)
        elif aura == AURA_MOD_RATING:
            stats.extend(rating_stats(misc, amount))
        elif aura in single_stat_auras:
            stats.append((single_stat_auras[aura], amount))
        elif aura in POWER_STAT_AURAS and misc == POWER_MANA:
            stats.append((POWER_STAT_AURAS[aura], amount))
        elif aura in SPELL_POWER_AURAS and (aura == AURA_MOD_HEALING_DONE or misc & MAGIC_SCHOOLS):
            spell_power = max(spell_power, amount)
    if spell_power:
        stats.append((45, spell_power))
    totals = dict(combine(stats))
    if 38 in totals:
        totals.pop(39, None)
    return tuple(totals.items())


def stat_buffs(spells, spell, depth=0, single_stat_auras=SINGLE_STAT_AURAS):
    if depth > MAX_TRIGGER_DEPTH:
        return ()
    if aura_stats(spells, spell, single_stat_auras=single_stat_auras):
        return (spell,)
    buffs = ()
    for effect, aura, trigger in spells.effects(spell):
        if trigger and (effect in TRIGGER_EFFECTS or aura in TRIGGER_AURAS) and trigger != spell:
            buffs += stat_buffs(spells, trigger, depth + 1, single_stat_auras)
    return buffs


def ascension_attack_power(weights, spell):
    return bool(weights.stat_proc_overrides.get(spell, {}).get('ascension_attack_power'))


def weapon_speed(item, weights):
    if item.item_class == ITEM_CLASS_WEAPON and item.delay:
        return item.delay / 1000.0
    return weights.stat_proc_attempt_interval


def proc_chance(item, spell, rate, spells, spell_procs, weights, on_hit, manual=None):
    manual = manual or {}
    if 'ppm' in manual:
        return min(1.0, manual['ppm'] * weapon_speed(item, weights) / 60.0)
    override = (0.0, 0.0, 0) if on_hit else spell_procs.get(spell, (0.0, 0.0, 0))
    ppm = rate or override[1]
    if ppm:
        return min(1.0, ppm * weapon_speed(item, weights) / 60.0)
    chance = override[0] or spells.proc_chance(spell)
    if on_hit and chance >= ALWAYS_PROCS:
        chance = weapon_speed(item, weights) * WEAPON_PROC_CHANCE_PER_SECOND
    return min(1.0, chance / 100.0)


def proc_cooldown(spell, spells, spell_procs, on_hit):
    cooldown = spells.recovery(spell) if on_hit else spell_procs.get(spell, (0.0, 0.0, 0))[2]
    return cooldown / 1000.0


def proc_uptime(chance, cooldown, duration, weights):
    if chance <= 0 or duration <= 0:
        return None
    return min(1.0, duration / (cooldown + weights.stat_proc_chance_factor / chance))


def condition_factor(spells, spell, weights):
    text = spells.description(spell)
    factor = 1.0
    if weights.health_threshold_pattern and weights.health_threshold_pattern.search(text):
        factor *= weights.health_threshold_factor
    if weights.avoid_pattern and weights.avoid_pattern.search(text):
        factor *= weights.avoid_factor
    return factor


def proc_debuffs(spells, spell, weights, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return ()
    if debuff_points(spells, spell, weights):
        return (spell,)
    found = ()
    for effect, aura, trigger in spells.effects(spell):
        if trigger and (effect in TRIGGER_EFFECTS or aura in TRIGGER_AURAS) and trigger != spell:
            found += proc_debuffs(spells, trigger, weights, depth + 1)
    return found


def stat_procs(item, spells, durations, spell_procs, weights):
    debuff_stat = weights.proc_debuff_stat

    def effects(spell, depth=0):
        buffs = stat_buffs(spells, spell, depth)
        buffs += tuple(buff for buff in stat_buffs(spells, spell, depth, ON_USE_STAT_AURAS)
                       if buff not in buffs and ascension_attack_power(weights, buff))
        debuffs = proc_debuffs(spells, spell, weights, depth) if debuff_stat else ()
        return buffs + tuple(debuff for debuff in debuffs if debuff not in buffs)

    sources = [(spell, rate, effects(spell), True)
               for spell, rate in itertools.zip_longest(item.proc_spells, item.proc_rates, fillvalue=0.0)]
    for spell in equip_effects(item):
        for _, aura, trigger in spells.effects(spell):
            if aura in PROC_AURAS and trigger:
                sources.append((spell, 0.0, effects(trigger, 1), False))
    caster_weapon = weapon_bonus_applies(item, weights)
    procs = []
    for spell, rate, buffs, on_hit in sources:
        cooldown = proc_cooldown(spell, spells, spell_procs, on_hit)
        for buff in buffs:
            manual = {**weights.stat_proc_overrides.get(spell, {}), **weights.stat_proc_overrides.get(buff, {})}
            chance = proc_chance(item, spell, rate, spells, spell_procs, weights, on_hit, manual)
            chance *= manual.get('chance_factor', 1.0)
            duration = durations.get(spells.duration_index(buff), 0) / 1000.0
            buff_stats = aura_stats(spells, buff, weights.others_mana_factor, weights.others_only_factor,
                                    weights.single_school_factor,
                                    single_stat_auras=ON_USE_STAT_AURAS if ascension_attack_power(weights, buff)
                                    else SINGLE_STAT_AURAS)
            stats = tuple((stat, value) for stat, value in buff_stats
                          if stat in weights.stats and not (on_hit and caster_weapon and stat in SPELL_POWER_STATS))
            if not stats and debuff_stat:
                points = debuff_points(spells, buff, weights)
                stats = ((debuff_stat, points),) if points > 0 else ()
            if not stats:
                continue
            uptime = manual['uptime'] if 'uptime' in manual else proc_uptime(chance, cooldown, duration, weights)
            short = 0 < duration <= weights.short_buff_seconds
            factor = manual.get('factor', 1.0) * (weights.short_buff_factor if short else 1.0)
            factor *= condition_factor(spells, spell, weights)
            if 'points' in manual and uptime:
                worth = sum(weights.stats[stat] * value for stat, value in stats) * uptime * factor
                factor *= manual['points'] / worth if worth else 0.0
            procs.append(StatProc(spell, buff, chance, cooldown, duration, stats, uptime, factor, short))
    return tuple(procs)


def proc_stat_factor(proc, stat, weights):
    single_haste = weights.single_haste_factor if proc.short and stat in SINGLE_HASTE_STATS else 1.0
    return proc.uptime * proc.factor * single_haste


def proc_effect_parts(spells, durations, spell, weights, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return 0.0, 0.0, ()
    mana, rage, resistances = 0.0, 0.0, ()
    for (effect, aura, trigger), (amount, misc, target) in zip(spells.effects(spell), spells.amounts(spell)):
        friendly_gain = amount > 0 and target in FRIENDLY_TARGETS
        if effect == EFFECT_APPLY_AURA and aura == AURA_MOD_RESISTANCE and friendly_gain and misc & MAGIC_SCHOOLS:
            resistances += ((weights.on_use_resistance_weight * amount, spell_duration(spells, durations, spell)),)
        if effect == EFFECT_ENERGIZE and friendly_gain and misc == POWER_MANA:
            mana += weights.stats.get(0, 0.0) * amount
        if effect == EFFECT_ENERGIZE and friendly_gain and misc == POWER_RAGE:
            rage += amount / RAGE_UNITS
        if trigger and trigger != spell and (effect in TRIGGER_EFFECTS or aura in TRIGGER_AURAS):
            more_mana, more_rage, found = proc_effect_parts(spells, durations, trigger, weights, depth + 1)
            mana += more_mana
            rage += more_rage
            resistances += found
    return mana, rage, resistances


def tooltip_cooldown(text):
    match = TOOLTIP_COOLDOWN.search(text or '')
    if not match:
        return 0.0
    if match.group(3):
        return float(match.group(3))
    return float(match.group(1)) * (60.0 if match.group(2).lower() == 'min' else 1.0)


def proc_effect_points(item, spells, durations, spell_procs, weights):
    sources = [(spell, rate, spell, True)
               for spell, rate in itertools.zip_longest(item.proc_spells, item.proc_rates, fillvalue=0.0) if spell]
    for spell in equip_effects(item):
        sources.extend((spell, 0.0, trigger, False)
                       for _, aura, trigger in spells.effects(spell) if aura in PROC_AURAS and trigger)
    rage_override = weights.proc_rage_overrides.get(base_name(item, weights))
    points = 0.0
    for spell, rate, effect_spell, on_hit in sources:
        mana, rage, resistances = proc_effect_parts(spells, durations, effect_spell, weights, 0 if on_hit else 1)
        if rage and rage_override is not None:
            rage = rage_override
        restore = mana + rage * weights.rage_weight
        if not restore and not resistances:
            continue
        chance = proc_chance(item, spell, rate, spells, spell_procs, weights, on_hit)
        cooldown = (proc_cooldown(spell, spells, spell_procs, on_hit)
                    or tooltip_cooldown(spells.description(spell)))
        worth = restore / cooldown if cooldown else restore * chance
        for value, duration in resistances:
            uptime = proc_uptime(chance, cooldown, duration, weights) if cooldown else None
            worth += value * (chance if uptime is None else min(chance, uptime))
        points += worth * condition_factor(spells, spell, weights)
    return points if points >= MIN_PROC_EFFECT_POINTS else 0.0


def proc_equivalents(procs, weights):
    extra = [(stat, value * proc_stat_factor(proc, stat, weights))
             for proc in procs if proc.uptime is not None for stat, value in proc.stats]
    return combine(extra)


def fixed_stats(item, spells, weights):
    stats = []
    if item.bonus_armor > 0:
        stats.append((BONUS_ARMOR_STAT, item.bonus_armor))
    school = weights.single_school_factor
    equip = []
    for spell in equip_effects(item):
        effects = spells.effects(spell)
        if any(aura in PROC_AURAS and trigger for _, aura, trigger in effects):
            continue
        equip.extend(aura_stats(spells, spell, single_school_factor=school))
        for _, aura, trigger in effects:
            if aura == AURA_PERIODIC_TRIGGER_SPELL and trigger:
                stacks = max(1, spells.stacks(trigger))
                equip.extend((stat, value * stacks)
                             for stat, value in aura_stats(spells, trigger, single_school_factor=school))
    factor = weights.worldforged_equip_factor if 'Worldforged' in family(item) else 1.0
    stats.extend((stat, value * factor) for stat, value in equip)
    for spell in item.use_spells:
        stats.extend(weights.on_use_overrides.get(spell, ()))
    return tuple((stat, value) for stat, value in combine(stats) if stat in weights.stats)


def read_item_cooldowns(path):
    cooldowns = {}
    if not path:
        return cooldowns
    lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    header = lines[0].split(',')
    tail = len(header) - 2
    for line in lines[1:]:
        fields = line.split(',')
        if len(fields) < len(header):
            continue
        row = dict(zip(header[2:], fields[len(fields) - tail:]))
        entry = int(fields[0])
        for slot in range(1, 6):
            spell = int(row.get('spellid_%d' % slot) or 0)
            if spell and int(row.get('spelltrigger_%d' % slot) or -1) == TRIGGER_ON_USE:
                cooldowns[(entry, spell)] = (int(row['spellcooldown_%d' % slot]),
                                             int(row['spellcategorycooldown_%d' % slot]))
    return cooldowns


def cooldown_lookup(cooldowns, items, weights):
    names = {item.entry: base_name(item, weights) for item in items}
    lookup = dict(cooldowns)
    for (entry, spell), value in sorted(cooldowns.items()):
        if entry in names:
            lookup.setdefault((names[entry], spell), value)
            lookup.setdefault((names[entry], None), value)
    return lookup


def use_cooldown(item, spell, spells, lookup, weights):
    name = base_name(item, weights)
    own, category = (lookup.get((item.entry, spell)) or lookup.get((name, spell)) or lookup.get((name, None))
                     or (-1, -1))
    if own > 0:
        return own / 1000.0
    if spells.recovery(spell) > 0:
        return spells.recovery(spell) / 1000.0
    if category / 1000.0 >= weights.on_use_min_category_cooldown > 0:
        return category / 1000.0
    return 0.0


def spell_duration(spells, durations, spell):
    return max(0, durations.get(spells.duration_index(spell), 0)) / 1000.0


def resistance_points(spells, spell, weights):
    points = 0.0
    for (effect, aura, _), (amount, misc, target) in zip(spells.effects(spell), spells.amounts(spell)):
        if effect != EFFECT_APPLY_AURA or aura != AURA_MOD_RESISTANCE or amount <= 0 or target not in FRIENDLY_TARGETS:
            continue
        if misc & MAGIC_SCHOOLS:
            points += weights.on_use_resistance_weight * amount
        if misc & PHYSICAL_SCHOOL:
            points += weights.stats[BONUS_ARMOR_STAT] * amount
    return points


def debuff_points(spells, spell, weights):
    stats = [(stat, -value) for stat, value in aura_stats(spells, spell, hostile=True,
                                                         single_stat_auras=ON_USE_STAT_AURAS)
             if stat in weights.stats and value < 0]
    points = weights.enemy_stat_debuff_factor * sum(weights.stats[stat] * value for stat, value in stats)
    for (effect, aura, _), (amount, misc, target) in zip(spells.effects(spell), spells.amounts(spell)):
        hostile = target and target not in FRIENDLY_TARGETS
        if effect != EFFECT_APPLY_AURA or aura != AURA_MOD_RESISTANCE or amount >= 0 or not hostile:
            continue
        if misc & MAGIC_SCHOOLS:
            points -= weights.on_use_resistance_weight * amount
        if misc & PHYSICAL_SCHOOL:
            points -= weights.on_use_armor_debuff_weight * amount
    return points


def creature_attack_power(spells, spell):
    versus = (AURA_MOD_MELEE_ATTACK_POWER_VERSUS, AURA_MOD_RANGED_ATTACK_POWER_VERSUS)
    return max((amount for (effect, aura, _), (amount, _, target) in zip(spells.effects(spell), spells.amounts(spell))
                if effect == EFFECT_APPLY_AURA and aura in versus and target in FRIENDLY_TARGETS and amount > 0),
               default=0.0)


def use_buff_points(spells, durations, spell, weights, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return 0.0, 0.0
    stats = [(stat, value) for stat, value in aura_stats(spells, spell, single_stat_auras=ON_USE_STAT_AURAS)
             if stat in weights.stats]
    worth = sum(weights.stats[stat] * value for stat, value in stats) + resistance_points(spells, spell, weights)
    worth += debuff_points(spells, spell, weights)
    worth += creature_attack_power(spells, spell) * weights.on_use_creature_attack_power_weight
    if worth:
        return worth, spell_duration(spells, durations, spell)
    for (effect, aura, trigger), (amount, _, _) in zip(spells.effects(spell), spells.amounts(spell)):
        if trigger and trigger != spell and effect == EFFECT_TRIGGER_SPELL_WITH_VALUE:
            worth, duration = use_buff_points(spells, durations, trigger, weights, depth + 1)
            base = spells.amounts(trigger)[0][0]
            if worth and base:
                return worth * amount / base, duration
        if trigger and trigger != spell and (effect in TRIGGER_EFFECTS or aura in TRIGGER_AURAS):
            worth, duration = use_buff_points(spells, durations, trigger, weights, depth + 1)
            if worth:
                return worth, duration
    return 0.0, 0.0


def use_damage(spells, durations, spell, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return 0.0
    total = 0.0
    duration = spell_duration(spells, durations, spell)
    effects = zip(spells.effects(spell), spells.amounts(spell), spells.amplitudes(spell))
    for (effect, aura, trigger), (amount, _, target), amplitude in effects:
        ticks = duration * 1000.0 / amplitude if amplitude and duration else 1.0
        hurts_self = target in FRIENDLY_TARGETS
        if effect == EFFECT_SCHOOL_DAMAGE and not hurts_self:
            total += max(0.0, amount)
        elif effect == EFFECT_APPLY_AURA and aura == AURA_PERIODIC_DAMAGE and not hurts_self:
            total += max(0.0, amount) * ticks
        elif trigger and trigger != spell and aura == AURA_PERIODIC_TRIGGER_SPELL:
            total += use_damage(spells, durations, trigger, depth + 1) * ticks
        elif trigger and trigger != spell and effect in TRIGGER_EFFECTS:
            total += use_damage(spells, durations, trigger, depth + 1)
    return total


def use_health(spells, spell, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return 0.0
    total = 0.0
    for (effect, aura, trigger), (amount, _, target) in zip(spells.effects(spell), spells.amounts(spell)):
        if effect == EFFECT_APPLY_AURA and aura in HEALTH_AURAS and target in FRIENDLY_TARGETS:
            total += max(0.0, amount)
        elif trigger and trigger != spell and effect in TRIGGER_EFFECTS:
            total += use_health(spells, trigger, depth + 1)
    return total


def use_absorb(spells, spell, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return 0.0
    total = 0.0
    for (effect, aura, trigger), (amount, schools, target) in zip(spells.effects(spell), spells.amounts(spell)):
        if effect == EFFECT_APPLY_AURA and aura == AURA_SCHOOL_ABSORB and schools and target in FRIENDLY_TARGETS:
            total += max(0.0, amount)
        elif trigger and trigger != spell and effect in TRIGGER_EFFECTS:
            total += use_absorb(spells, trigger, depth + 1)
    return total


def on_use_ranks(items, weights):
    levels = {}
    for item in items:
        name = base_name(item, weights)
        if isinstance(weights.on_use_costs.get(name), list):
            levels.setdefault(name, set()).add(item.item_level)
    ranks = {}
    for name, found in levels.items():
        if len(found) != len(weights.on_use_costs[name]):
            raise SystemExit('on_use cost for %s lists %d ranks, items have %d item levels %s'
                             % (name, len(weights.on_use_costs[name]), len(found), sorted(found)))
        order = {level: index for index, level in enumerate(sorted(found))}
        ranks.update({item.entry: order[item.item_level] for item in items if base_name(item, weights) == name})
    return ranks


def mythic_level(item):
    match = MYTHIC_LEVEL.search(item.description)
    return int(match.group(1)) if match else 0


def read_profession_items(path):
    if not path:
        return frozenset()
    lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    return frozenset(int(line.split(',', 1)[0]) for line in lines[1:] if line.strip())


def profession_entries(entries, items, weights):
    names = {base_name(item, weights) for item in items if item.entry in entries}
    return frozenset(entries) | {item.entry for item in items if base_name(item, weights) in names}


def on_use_cost(item, spells, durations, cooldowns, ranks, weights, professions=frozenset()):
    if not weights.on_use_stat or not item.use_spells:
        return 0.0, ''
    given = weights.on_use_costs.get(base_name(item, weights))
    if isinstance(given, dict):
        return given['per_mythic_level'] * mythic_level(item), 'given'
    if given is not None:
        return float(given[ranks[item.entry]] if isinstance(given, list) else given), 'given'
    if item.entry in professions:
        return 0.0, 'profession'
    if weights.on_use_free_pattern and any(weights.on_use_free_pattern.search(spells.description(spell))
                                           for spell in item.use_spells):
        return 0.0, 'free'
    points = 0.0
    for spell in item.use_spells:
        if spell in weights.on_use_overrides:
            continue
        cooldown = use_cooldown(item, spell, spells, cooldowns, weights)
        if cooldown <= 0:
            continue
        worth, duration = use_buff_points(spells, durations, spell, weights)
        points += worth * (proc_uptime(1.0, cooldown, duration, weights) or 0.0)
        points += use_damage(spells, durations, spell) / cooldown * weights.on_use_damage_rate
        points += use_absorb(spells, spell) / cooldown * weights.on_use_absorb_rate
        points += use_health(spells, spell) / cooldown * weights.on_use_health_rate
    return points, 'formula' if points else ''


def read_spell_procs(path):
    if not path:
        return {}
    handle, reader = open_csv(path)
    with handle:
        return {abs(number(row, 'SpellId')): (decimal(row, 'Chance'), decimal(row, 'ProcsPerMinute'),
                                              number(row, 'Cooldown'))
                for row in reader}


def deals_damage(spells, spell, depth=0):
    if depth > MAX_TRIGGER_DEPTH:
        return False
    for effect, aura, trigger in spells.effects(spell):
        if effect in DAMAGE_EFFECTS or aura in DAMAGE_AURAS:
            return True
        chained = effect in TRIGGER_EFFECTS or aura in TRIGGER_AURAS
        if trigger and chained and deals_damage(spells, trigger, depth + 1):
            return True
    return False


def procs_damage(spells, spell):
    for _, aura, trigger in spells.effects(spell):
        if aura == AURA_PROC_TRIGGER_DAMAGE:
            return True
        if aura in PROC_AURAS and trigger and deals_damage(spells, trigger, 1):
            return True
    return False


def damage_procs(item, spells, priced_by=''):
    if priced_by in ('given', 'profession'):
        return ()
    hits = tuple(spell for spell in item.proc_spells if deals_damage(spells, spell))
    return hits + tuple(spell for spell in equip_effects(item) if procs_damage(spells, spell))


def damage_shields(item, spells):
    return tuple(spell for spell in equip_effects(item)
                 if any(aura == AURA_DAMAGE_SHIELD for _, aura, _ in spells.effects(spell)))


SPECIAL_SKIPS = ('legendary', 'quality', 'slot', 'random_stats', 'scaling_distribution', 'no_stats', 'negative_stat',
                 'unknown_stat', 'beyond_budget_table')
SPECIAL_FLAGS = ('damage_proc', 'stat_proc', 'stat_proc_unpriced', 'proc_spells', 'on_use', 'equip_effects',
                 'caster_weapon_spell_power', 'ladder_unresolved')


def special_reasons(item, result, weights):
    if family(item) in weights.excluded_families:
        return []
    reasons = [flag for flag in SPECIAL_FLAGS if flag in result.flags]
    if result.status.startswith('skipped:') and result.status.split(':', 1)[1] in SPECIAL_SKIPS:
        reasons.append(result.status)
    if result.status == 'no_fit':
        reasons.append('no_fit')
    return reasons


def describe_spells(spells, texts):
    return ' | '.join('%d %s: %s' % (spell, *texts.get(spell, ('?', ''))) for spell in spells)


def write_special(path, weights, rows, spell_path):
    special = [(row, special_reasons(row[0], row[2], weights)) for row in rows]
    special = [(row, reasons) for row, reasons in special if reasons]
    wanted = {spell for (item, *_), _ in special
              for spell in item.proc_spells + item.use_spells + equip_effects(item)}
    texts = load_spell_texts(spell_path, wanted)
    with Path(path).open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle, delimiter=';')
        writer.writerow(['entry', 'name', 'family', 'quality', 'inventory_type', 'item_level', 'rule', 'status',
                         'reasons', 'proc_share', 'proc_stats', 'procs', 'on_use', 'equip_effects', 'item_set',
                         'stats_before', 'stats_after'])
        for (item, rule, result, _, _, _), reasons in special:
            writer.writerow([item.entry, item.name.replace('\n', ' '), family(item), item.quality,
                             item.inventory_type, item.item_level, rule, result.status, ' '.join(reasons),
                             format_share(result.proc_share), format_proc_stats(result.proc_stats, weights),
                             describe_spells(item.proc_spells, texts), describe_spells(item.use_spells, texts),
                             describe_spells(equip_effects(item), texts), item.item_set or '',
                             format_stats(item.stats, weights), format_stats(result.stats, weights)])
    counts = {}
    for _, reasons in special:
        for reason in reasons:
            counts[reason] = counts.get(reason, 0) + 1
    return len(special), counts


def write_procs(path, weights, rows, spell_path):
    procs = {}
    for item, _, result, _, _, _ in rows:
        for spell in result.damage_procs:
            procs.setdefault(spell, []).append((item, result))
    texts = load_spell_texts(spell_path, set(procs))
    with Path(path).open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle, delimiter=';')
        writer.writerow(['spell', 'name', 'tooltip', 'proc_share', 'items', 'with_stats', 'proc_only', 'item_levels',
                         'item_names'])
        for spell, users in sorted(procs.items(), key=lambda entry: (-len(entry[1]), entry[0])):
            name, tooltip = texts.get(spell, ('?', ''))
            levels = [item.item_level for item, _ in users]
            proc_only = sum(result.status == 'skipped:no_stats' for _, result in users)
            names = sorted({item.name.replace('\n', ' ') for item, _ in users})
            shares = sorted({result.proc_share for _, result in users if result.status != 'skipped:no_stats'})
            writer.writerow([spell, name, tooltip, format_shares(weights.damage_proc_overrides.get(spell), shares),
                             len(users), len(users) - proc_only, proc_only, '%d-%d' % (min(levels), max(levels)),
                             ', '.join(names[:6]) + (' (+%d more)' % (len(names) - 6) if len(names) > 6 else '')])
    return len(procs)


def format_share(share):
    return '%.2f' % share if share else ''


def format_shares(override, shares):
    if override is not None:
        return '%.2f' % override
    if not shares:
        return ''
    if len(shares) == 1:
        return format_share(shares[0])
    return '%s-%s' % (format_share(shares[0]), format_share(shares[-1]))


def load_captured(path, wanted):
    captured = {}
    _, fields, size, body = read_dbc(path)
    if fields != ITEM_STAT_FIELDS:
        raise ValueError('%s has %d fields, expected %d' % (path, fields, ITEM_STAT_FIELDS))
    for row in struct.iter_unpack('<3I20i16I', body):
        item_level = wanted.get(row[1])
        if item_level is None or row[2] != item_level:
            continue
        captured[row[1]] = tuple((row[3 + index * 2], row[4 + index * 2]) for index in range(10)
                                 if row[4 + index * 2])
    return captured


NUMERIC_FIELD = re.compile(r'-?\d+(\.\d+)?|NULL')
TEXT_COLUMNS = ('name', 'description')
LINE_PLACEHOLDER = '\x1f'


def repair_unquoted_text(fields, header, delimiter):
    text_indexes = [header.index(column) for column in TEXT_COLUMNS if column in header]
    if len(fields) <= len(header) or len(text_indexes) != 2 or text_indexes[1] != len(header) - 1:
        return fields
    first, last = text_indexes
    between = last - first - 1
    for split in range(first + 1, len(fields) - between + 1):
        numbers = fields[split:split + between]
        if all(NUMERIC_FIELD.fullmatch(value) for value in numbers):
            return (fields[:first] + [delimiter.join(fields[first:split])] + numbers
                    + [delimiter.join(fields[split + between:])])
    return fields


def logical_records(lines, delimiter):
    starts_record = re.compile(r'-?\d+' + re.escape(delimiter))
    record = None
    for line in lines:
        line = line.rstrip('\r\n')
        if record is None or starts_record.match(line):
            if record is not None:
                yield record
            record = line
        else:
            record += '\n' + line
    if record is not None:
        yield record


def split_record(record, header, dialect):
    joined = record.replace('\n', LINE_PLACEHOLDER)
    try:
        fields = next(csv.reader([joined], dialect=dialect), [])
    except csv.Error:
        fields = []
    if len(fields) != len(header):
        fields = repair_unquoted_text(joined.split(dialect.delimiter), header, dialect.delimiter)
    return [field.replace(LINE_PLACEHOLDER, '\n') for field in fields]


def dict_rows(handle, dialect):
    header = next(csv.reader([handle.readline()], dialect=dialect))
    for record in logical_records(handle, dialect.delimiter):
        yield dict(zip(header, split_record(record, header, dialect)))


def open_csv(path):
    handle = Path(path).open(encoding='utf-8-sig', newline='')
    sample = handle.readline()
    handle.seek(0)
    dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
    return handle, dict_rows(handle, dialect)


def number(row, column):
    value = (row.get(column) or '').strip()
    if value in ('', 'NULL'):
        return 0
    return int(float(value))


def decimal(row, column):
    value = (row.get(column) or '').strip()
    return 0.0 if value in ('', 'NULL') else float(value)


def proc_rates(row, trigger):
    return tuple(decimal(row, 'spellppmRate_%d' % index) for index in range(1, 6)
                 if number(row, 'spellid_%d' % index) and number(row, 'spelltrigger_%d' % index) == trigger)


def text(row, column):
    value = row.get(column) or ''
    return '' if value == 'NULL' else value


def spells_with_trigger(row, trigger):
    return tuple(number(row, 'spellid_%d' % index) for index in range(1, 6)
                 if number(row, 'spellid_%d' % index) and number(row, 'spelltrigger_%d' % index) == trigger)


def read_items(path):
    handle, reader = open_csv(path)
    with handle:
        items = []
        for row in reader:
            slots = tuple(index for index in range(1, STAT_SLOTS + 1) if number(row, 'stat_value%d' % index))
            stats = tuple((number(row, 'stat_type%d' % index), number(row, 'stat_value%d' % index)) for index in slots)
            items.append(Item(
                entry=number(row, 'entry'), name=text(row, 'name'), quality=number(row, 'Quality'),
                item_class=number(row, 'class'), subclass=number(row, 'subclass'),
                inventory_type=number(row, 'InventoryType'), item_level=number(row, 'ItemLevel'), stats=stats,
                required_level=number(row, 'RequiredLevel'),
                scaling_distribution=number(row, 'ScalingStatDistribution'),
                random_property=number(row, 'RandomProperty'), random_suffix=number(row, 'RandomSuffix'),
                sockets=tuple(number(row, 'socketColor_%d' % index) for index in range(1, 4)),
                equip_spells=spells_with_trigger(row, TRIGGER_ON_EQUIP),
                proc_spells=spells_with_trigger(row, TRIGGER_CHANCE_ON_HIT),
                use_spells=spells_with_trigger(row, TRIGGER_ON_USE),
                item_set=number(row, 'itemset'), description=text(row, 'description'),
                proc_rates=proc_rates(row, TRIGGER_CHANCE_ON_HIT), delay=number(row, 'delay'),
                bonus_armor=decimal(row, 'ArmorDamageModifier'), slots=slots))
        return items


def read_sources(path):
    handle, reader = open_csv(path)
    with handle:
        sources = {}
        for row in reader:
            sources.setdefault(number(row, 'entry'), []).append(
                (number(row, 'map'), number(row, 'difficulty'), text(row, 'source')))
        return sources


def slot_values(item, stats):
    values = dict.fromkeys(range(1, STAT_SLOTS + 1), 0)
    values.update(zip(item.stat_slots(), (value for _, value in stats)))
    return values


def retype_items(items, weights):
    own = weights.copy_own_stats()
    def copy_key(item):
        types = frozenset(stat for stat, _ in item.stats if stat not in own)
        return base_name(item, weights), item.inventory_type, item.item_level, types

    first_normals = {}
    for item in items:
        if not weights.is_pvp_copy(item) and weights.in_scope(item):
            first_normals.setdefault(copy_key(item), item)
    normals_with_own = {key for key, normal in first_normals.items()
                        if any(stat in own for stat, _ in normal.stats)}
    retyped = []
    for item in items:
        types, equal = weights.stat_retypes.get(base_name(item, weights), ({}, frozenset()))
        if weights.pvp_copy_drop_own and weights.is_pvp_copy(item) \
                and copy_key(item) not in normals_with_own:
            types = {**types, **dict.fromkeys(own, 0)}
        if not any(stat in types for stat, _ in item.stats):
            retyped.append(item)
            continue
        stats, slots, moved = [], [], []
        for (stat, value), slot in zip(item.stats, item.stat_slots()):
            new = types.get(stat, stat)
            if new != stat:
                moved.append((slot, new))
            if new:
                stats.append((new, value))
                slots.append(slot)
        top = max((value for stat, value in stats if stat in equal), default=0)
        stats = [(stat, top if stat in equal else value) for stat, value in stats]
        retyped.append(dataclasses.replace(item, stats=tuple(stats), slots=tuple(slots), retyped=tuple(moved)))
    return retyped


def update_statement(item, stats):
    values = slot_values(item, stats)
    assignments = ', '.join(['`stat_type%d` = %d' % (slot, stat) for slot, stat in item.retyped]
                            + ['`stat_value%d` = %d' % (slot, value) for slot, value in values.items()])
    return 'UPDATE `item_template` SET %s WHERE `entry` = %d;' % (assignments, item.entry)


def format_stats(stats, weights):
    return ' '.join('%s=%d' % (weights.names.get(stat, str(stat)), value) for stat, value in stats)


def format_proc_stats(stats, weights):
    return ' '.join('%s=%.1f' % (weights.names.get(stat, str(stat)), value) for stat, value in stats)


def format_level(level):
    return '' if level is None else '%.2f' % level


def analyse(arguments):
    weights = Weights.load(arguments.weights)
    data = Path(arguments.dbc)
    curves = build_curves(load_rand_prop_points(data / 'RandPropPoints.dbc'), weights)
    map_types = load_map_types(data / 'Map.dbc')
    spells = SpellEffects(data / 'Spell.dbc')
    every_item = retype_items(read_items(arguments.items), weights)
    items = [item for item in every_item if weights.in_scope(item)]
    if arguments.collectable:
        kept = collectable(every_item, read_collectable(arguments.collectable), spells.created_items(), weights)
        dropped = [item for item in items if item.entry not in kept]
        items = [item for item in items if item.entry in kept]
        print('%d items left out: no loot, vendor, quest, craft or CoA source for them or a same-name copy'
              % len(dropped))
        if arguments.uncollectable:
            write_uncollectable(arguments.uncollectable, dropped)
    items = normalize_caster_spell_power(follow_base_ratios(items, weights), weights)
    sources = read_sources(arguments.sources) if arguments.sources else {}
    captured = {}
    item_stat = data / 'ItemStat.dbc'
    if item_stat.is_file() and not arguments.skip_ascension:
        captured = load_captured(item_stat, {item.entry: item.item_level for item in items})
    if not weights.budget_from_item_level:
        curves.update(target_curves(curves, load_scales(arguments.scales), weights))
    durations = load_durations(data / 'SpellDuration.dbc')
    spell_procs = read_spell_procs(arguments.spell_procs)
    cooldowns = cooldown_lookup(read_item_cooldowns(arguments.on_use_cooldowns), every_item, weights)
    context = (sources, map_types, spells, durations, spell_procs, captured, cooldowns, on_use_ranks(items, weights),
               profession_entries(read_profession_items(getattr(arguments, 'profession_items', None)), every_item,
                                  weights))
    rows = build_rows(items, weights, curves, context)
    if weights.budget_from_item_level and weights.quality_budget.get('epic', 1.0) == 1.0 and any(
            share != 1.0 for share in weights.quality_budget.values()):
        full = dataclasses.replace(weights, quality_budget={}, _slot_variants={})
        full_curves = build_curves(load_rand_prop_points(data / 'RandPropPoints.dbc'), full)
        epic = {row[0].entry: row for row in build_rows(items, full, full_curves, context)
                if row[0].quality == EPIC_QUALITY}
        rows = [epic.get(row[0].entry, row) for row in rows]
        print('%d epic items kept at the full item-level budget' % len(epic))
    print('%d rank bonuses applied' % apply_rank_bonuses(rows, weights))
    print('%d Bloodforged copies mirror their normal item' % sync_copies(rows, weights))
    mark_retyped(rows)
    return weights, curves, rows


def build_rows(items, weights, curves, context):
    sources, map_types, spells, durations, spell_procs, captured, cooldowns, ranks, professions = context
    rows = []
    for item in items:
        rule = rule_for(item, sources.get(item.entry, []), map_types, weights)
        group = calibration_group(item, weights)
        fixed = fixed_stats(item, spells, weights)
        points, priced_by = on_use_cost(item, spells, durations, cooldowns, ranks, weights, professions)
        if item.entry in professions and priced_by != 'given':
            priced_by = 'profession'
        text_points = effect_text_points(item, spells, weights)
        effect_points = (0.0 if priced_by == 'profession'
                         else proc_effect_points(item, spells, durations, spell_procs, weights))
        if points + text_points + effect_points > 0:
            fixed += ((weights.on_use_stat, points + text_points + effect_points),)
        factor, count = stat_count_factor(item, spells, weights.for_item(item))
        result = rebalance(item, rule, curves, weights, group=group, budget_factor=factor,
                           damage_procs=damage_procs(item, spells, priced_by),
                           stat_procs=() if priced_by == 'profession'
                           else stat_procs(item, spells, durations, spell_procs, weights),
                           fixed=fixed, damage_shields=damage_shields(item, spells))
        if item.ratio_from:
            result.flags.append('base_ratio:%d' % item.ratio_from)
        if factor != 1.0:
            result.flags.append('stat_count:%d' % count)
        if text_points:
            result.flags.append('effect_cost:%g' % text_points)
        if effect_points:
            result.flags.append('proc_effect:%g' % round(effect_points, 2))
        if priced_by == 'profession':
            result.flags.append('profession_free')
        elif priced_by:
            result.flags.append('on_use_cost:%s' % priced_by)
        ascension = captured.get(item.entry)
        ascension_level = None
        scale = 1.0
        curve = curve_for(item, curves, group)
        base_curve = curve_for(item, curves)
        if curve and base_curve:
            scale = curve.at(item.item_level) / base_curve.at(item.item_level)
        if ascension and curve and all(stat in weights.stats and value > 0 for stat, value in ascension):
            ascension_level = curve.level_for(spend(ascension, weights))
        rows.append((item, rule, result, ascension, ascension_level, scale))
    raised = fix_ladders([(row[0], row[2]) for row in rows], curves, weights)
    print('%d ladder steps raised' % raised)
    rows, copied = apply_pvp_copies(rows, weights)
    print('%d PvP copies took their normal item\'s stats' % copied)
    adjusted = apply_manual_adjustments(rows, weights)
    print('%d manual adjustments applied' % adjusted)
    mark_retyped(rows)
    return rows


def mark_retyped(rows):
    for item, _, result, *_ in rows:
        if item.retyped and result.status != 'rebalanced':
            result.status = 'rebalanced'
            result.flags.append('retyped_only')
        elif item.export_stats and result.status == 'unchanged' and result.stats != item.export_stats:
            result.status = 'rebalanced'


def effect_text_points(item, spells, weights):
    texts = [(spells.description(spell) or '').lower()
             for spell in tuple(item.use_spells) + equip_effects(item) + tuple(item.proc_spells)]
    return weights.effect_item_costs.get(base_name(item, weights), 0.0) + sum(
        points for text, points, slots in weights.effect_text_costs
        if (not slots or item.inventory_type in slots) and any(text in found for found in texts))


def uncounted_effect(spells, spell, weights):
    text = (spells.description(spell) or '').lower()
    if any(words in text for words, _, _ in weights.effect_text_costs):
        return True
    return bool(weights.on_use_free_pattern and weights.on_use_free_pattern.search(text))


def stat_count(item, spells, weights):
    stats = {stat for stat, value in item.stats if value > 0 and stat in weights.stats}
    uses = () if item.inventory_type in weights.stat_count_skip_use_slots else item.use_spells
    effects = set(uses) | set(item.proc_spells) | set(equip_effects(item))
    return len(stats) + sum(1 for spell in effects if not uncounted_effect(spells, spell, weights))


def stat_count_factor(item, spells, weights):
    table = weights.stat_count_budget
    count = stat_count(item, spells, weights)
    if not table or count <= 0 or base_name(item, weights) in weights.stat_count_exempt:
        return 1.0, count
    return table.get(min(count, max(table)), 1.0), count


def apply_rank_bonuses(rows, weights):
    lowest = {}
    for item, _, result, *_ in rows:
        name = base_name(item, weights)
        if name in weights.rank_bonuses and not weights.is_pvp_copy(item):
            for stat, _ in result.stats:
                if stat in weights.rank_bonuses[name]:
                    lowest[(name, stat)] = min(lowest.get((name, stat), item.item_level), item.item_level)
    applied = 0
    for item, _, result, *_ in rows:
        name = base_name(item, weights)
        if name not in weights.rank_bonuses or weights.is_pvp_copy(item) or result.status.startswith('skipped:'):
            continue
        bonus = weights.rank_bonuses[name]
        result.stats = tuple((stat, value + int(math.floor(bonus[stat] * item.item_level / lowest[(name, stat)] + 0.5))
                              if stat in bonus else value) for stat, value in result.stats)
        result.status = 'unchanged' if result.stats == (item.export_stats or item.stats) else 'rebalanced'
        result.flags.append('rank_bonus')
        applied += 1
    return applied


def sync_copies(rows, weights):
    own = weights.copy_own_stats()

    def key(item):
        return (base_name(item, weights), item.inventory_type, item.item_level,
                frozenset(stat for stat, _ in item.stats if stat not in own))

    normals = {}
    for edited in (True, False):
        for item, _, result, *_ in rows:
            if not weights.is_pvp_copy(item) and (result.status in ('rebalanced', 'unchanged')) == edited:
                normals.setdefault(key(item), (item, result))
    synced = 0
    for item, _, result, *_ in rows:
        match = normals.get(key(item)) if weights.is_pvp_copy(item) else None
        if not match:
            continue
        normal, normal_result = match
        written = normal_result.status == 'rebalanced'
        values = dict(normal_result.stats if written else normal.export_stats or normal.stats)
        stats = tuple((stat, values.get(stat, value)) for stat, value in item.stats)
        flag = 'pvp_copy:%d' % normal.entry
        if flag not in result.flags:
            result.flags = [entry for entry in result.flags if not entry.startswith('pvp_copy:')] + [flag]
        if stats != result.stats or result.status.startswith('skipped:') or result.status == 'no_fit':
            result.stats = stats
            result.status = 'unchanged' if stats == (item.export_stats or item.stats) else 'rebalanced'
            result.flags = [entry for entry in result.flags if entry != 'retyped_only']
            synced += 1
    return synced


def apply_manual_adjustments(rows, weights):
    adjusted = 0
    for item, _, result, *_ in rows:
        deltas = dict(weights.manual_adjustments.get(item.entry, ()))
        if not deltas or result.status.startswith('skipped:'):
            continue
        result.stats = tuple((stat, value + deltas.get(stat, 0)) for stat, value in result.stats)
        result.status = 'unchanged' if result.stats == item.stats else 'rebalanced'
        result.flags.append('manual_adjustment')
        adjusted += 1
    return adjusted


def read_collectable(path):
    handle, reader = open_csv(path)
    with handle:
        return {number(row, 'entry') for row in reader}


def base_name(item, weights):
    prefix = weights.pvp_copy_prefix
    return item.name[len(prefix):] if prefix and item.name.startswith(prefix) else item.name


def system_source(item, weights):
    if item.entry in weights.raid_gear_entries or item.quality <= weights.system_max_quality:
        return True
    if any(marker in family(item) for marker in weights.system_family_markers):
        return True
    return bool(weights.system_name_pattern and weights.system_name_pattern.search(item.name))


def load_raid_gear(path):
    if not Path(path).is_file():
        return frozenset()
    return frozenset(int(entry) for entry in RAID_GEAR_ROW.findall(Path(path).read_text(encoding='utf-8')))


def collectable(items, sourced, created, weights):
    obtainable = set(sourced) | set(created) | {item.entry for item in items if system_source(item, weights)}
    relatives = {(base_name(item, weights), item.inventory_type) for item in items if item.entry in obtainable}
    return {item.entry for item in items
            if item.entry in obtainable or (base_name(item, weights), item.inventory_type) in relatives}


def write_uncollectable(path, items):
    with Path(path).open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle, delimiter=';')
        writer.writerow(['entry', 'name', 'family', 'quality', 'inventory_type', 'item_level', 'required_level'])
        for item in sorted(items, key=lambda entry: (family(entry), entry.name, entry.entry)):
            writer.writerow([item.entry, item.name.replace('\n', ' '), family(item), item.quality, item.inventory_type,
                             item.item_level, item.required_level])


def pvp_counterpart(item, weights, normals):
    own = weights.copy_own_stats()
    types = [stat for stat, _ in item.stats if stat not in own]
    if not types or len(set(types)) != len(types):
        return None
    for normal, result in normals.get((base_name(item, weights), item.inventory_type, item.item_level), ()):
        copied = [stat for stat in result.stats if stat[0] not in own]
        values = dict(copied)
        if sorted(values) == sorted(types) and len(values) == len(copied):
            return normal, result, values
    return None


def fit_copy(item, stats, target, weights):
    bonus = bonus_for(item, weights)
    movable = [(stat, value) for stat, value in stats if stat not in bonus and value > 0]
    fixed = [(stat, value) for stat, value in stats if stat in bonus or value <= 0]
    budgeted_fixed = [(stat, value) for stat, value in fixed if stat not in bonus]
    if not movable or budget_cost(item, stats, weights) <= target:
        return stats
    credit = sum(weights.stats[stat] * -value for stat, value in budgeted_fixed)
    ideal = solve_scale(movable, (), target + credit, weights)
    exact = [value * ideal for _, value in movable]
    best = [max(1, math.floor(value)) for value in exact]

    def value(candidate):
        return cost([(stat, value) for (stat, _), value in zip(movable, candidate)] + budgeted_fixed, weights)

    for index in sorted(range(len(exact)), key=lambda position: best[position] - exact[position]):
        raised = best[:index] + [best[index] + 1] + best[index + 1:]
        if abs(value(raised) - target) < abs(value(best) - target) and value(raised) <= target + COPY_OVERSHOOT:
            best = raised
    replaced = dict(zip(movable, best))
    return tuple((stat, replaced.get((stat, value), value)) for stat, value in stats)


def apply_pvp_copies(rows, weights):
    normals = {}
    for item, rule, result, *_ in rows:
        if not weights.is_pvp_copy(item) and result.status in ('rebalanced', 'unchanged'):
            normals.setdefault((item.name, item.inventory_type, item.item_level), []).append((item, result, rule))
    lookup = {key: [(normal, result) for normal, result, _ in entries] for key, entries in normals.items()}
    rules = {normal.entry: rule for entries in normals.values() for normal, _, rule in entries}
    copied = 0
    updated = []
    for item, rule, result, *rest in rows:
        copyable = weights.is_pvp_copy(item) and not result.status.startswith('skipped:')
        match = pvp_counterpart(item, weights, lookup) if copyable else None
        if match:
            normal, normal_result, values = match
            own = weights.copy_own_stats()
            normal_own = dict(normal_result.stats) if weights.pvp_copy_exact else {}
            stats = tuple((stat, normal_own.get(stat, value) if stat in own else values[stat])
                          for stat, value in item.stats)
            if not weights.pvp_copy_exact:
                stats = fit_copy(item, stats, budget_cost(normal, normal_result.stats, weights), weights)
            result = Result('unchanged' if stats == item.stats else 'rebalanced', stats,
                            result.before if result.before is not None else normal_result.after, normal_result.after,
                            normal_result.ratio_error, result.flags + ['pvp_copy:%d' % normal.entry],
                            normal_result.damage_procs, normal_result.proc_share, normal_result.proc_stats)
            rule = rules[normal.entry]
            copied += 1
        updated.append((item, rule, result, *rest))
    return updated, copied


def write_report(path, weights, rows):
    with Path(path).open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['entry', 'name', 'family', 'group', 'quality', 'inventory_type', 'item_level', 'budget_scale',
                         'proc_share', 'proc_stats', 'fixed_stats', 'rule', 'status', 'level_before', 'level_after',
                         'ratio_error', 'stats_before', 'stats_after', 'ascension_level', 'ascension_stats', 'flags'])
        for item, rule, result, ascension, ascension_level, scale in rows:
            writer.writerow([item.entry, item.name, family(item), calibration_group(item, weights), item.quality,
                             item.inventory_type, item.item_level, '%.4f' % scale, format_share(result.proc_share),
                             format_proc_stats(result.proc_stats, weights),
                             format_proc_stats(result.fixed_stats, weights), rule, result.status,
                             format_level(result.before), format_level(result.after),
                             '%.4f' % result.ratio_error, format_stats(item.export_stats or item.stats, weights),
                             format_stats(result.stats, weights), format_level(ascension_level),
                             format_stats(ascension or (), weights), ' '.join(result.flags)])


def write_sql(path, rows, restore=(), items=None):
    lines = []
    written = set()
    for item, rule, result, _, _, _ in rows:
        if result.status != 'rebalanced':
            continue
        lines.append('-- %d %s (%s, item level %d): %s -> %s' % (
            item.entry, item.name.replace('\n', ' '), rule, item.item_level, format_level(result.before),
            format_level(result.after)))
        lines.append(update_statement(item, result.stats))
        written.add(item.entry)
    for entry in sorted(set(restore) - written):
        item = (items or {}).get(entry)
        if item is None:
            continue
        lines.append('-- %d %s: restore the original stats' % (entry, item.name.replace('\n', ' ')))
        lines.append(update_statement(item, item.stats))
    Path(path).write_text('\n'.join(lines) + '\n' if lines else '', encoding='utf-8', newline='\n')
    return len(lines) // 2


def read_sql_entries(path):
    if not path:
        return set()
    return {int(entry) for entry in SQL_ENTRY.findall(Path(path).read_text(encoding='utf-8'))}


def summary(rows):
    counts = {}
    for _, rule, result, _, _, _ in rows:
        key = (rule, result.status)
        counts[key] = counts.get(key, 0) + 1
    return '\n'.join('%-8s %-28s %d' % (rule, status, count) for (rule, status), count in sorted(counts.items()))


def parser():
    root = argparse.ArgumentParser(description='Audit and rebalance item stat budgets.')
    commands = root.add_subparsers(dest='command', required=True)
    names = commands.add_parser('expansion-names')
    names.add_argument('--stock', required=True, help='stock data/sql/base/db_world/item_template.sql')
    names.add_argument('--out', default=str(NAMES_FILE), help='output list of TBC and WotLK item names')
    calibration = commands.add_parser('calibrate')
    calibration.add_argument('--items', required=True, help='HeidiSQL CSV export of item_template rows')
    calibration.add_argument('--dbc', required=True, help='directory with RandPropPoints.dbc')
    calibration.add_argument('--weights', default=str(WEIGHTS_FILE))
    calibration.add_argument('--out', default=str(SCALES_FILE), help='budget scale JSON output path')
    calibration.add_argument('--collectable', help='CSV of entries a loot, vendor, quest or CoA table hands out')
    for name in ('audit', 'generate'):
        command = commands.add_parser(name)
        command.add_argument('--items', required=True, help='HeidiSQL CSV export of item_template rows')
        command.add_argument('--sources', help='CSV of entry,map,difficulty,source rows')
        command.add_argument('--dbc', required=True, help='directory with RandPropPoints, Map and ItemStat DBCs')
        command.add_argument('--weights', default=str(WEIGHTS_FILE))
        command.add_argument('--scales', default=str(SCALES_FILE), help='budget scale JSON from calibrate')
        command.add_argument('--report', help='audit CSV output path')
        command.add_argument('--special', help='CSV of items with procs, effects or stats the budget cannot price')
        command.add_argument('--procs', help='CSV of damage proc spells with their budget share and items')
        command.add_argument('--spell-procs', help='CSV export of spell_proc (SpellId, Chance, ProcsPerMinute, '
                                                   'Cooldown) for proc chances and internal cooldowns')
        command.add_argument('--skip-ascension', action='store_true', help='do not read ItemStat.dbc')
        command.add_argument('--on-use-cooldowns', help='CSV export of item_template entry, name and spellid/'
                                                       'spelltrigger/spellcooldown/spellcategory/'
                                                       'spellcategorycooldown 1-5 for on-use items')
        command.add_argument('--profession-items', help='CSV export of entry, name, ItemLevel, RequiredSkill, '
                                                        'RequiredSkillRank: their on-use and proc effects cost 0')
        command.add_argument('--collectable', help='CSV of entries a loot, vendor, quest or CoA table hands out')
        command.add_argument('--uncollectable', help='CSV output of the in-scope items left out as uncollectable')
        if name == 'generate':
            command.add_argument('--sql', required=True, help='UPDATE statements output path')
            command.add_argument('--restore-from', help='an applied rebalance SQL whose entries no longer edited are '
                                                        'restored to their original stats')
    return root


def run_expansion_names(arguments):
    names = expansion_names(stock_items(arguments.stock))
    Path(arguments.out).write_text('\n'.join(names) + '\n', encoding='utf-8', newline='\n')
    print('%d TBC and WotLK item names written to %s' % (len(names), arguments.out))
    return 0


def run_calibration(arguments):
    weights = Weights.load(arguments.weights)
    curves = build_curves(load_rand_prop_points(Path(arguments.dbc) / 'RandPropPoints.dbc'), weights)
    spells = SpellEffects(Path(arguments.dbc) / 'Spell.dbc')
    durations = load_durations(Path(arguments.dbc) / 'SpellDuration.dbc')
    every_item = read_items(arguments.items)
    kept = None
    if arguments.collectable:
        kept = collectable(every_item, read_collectable(arguments.collectable), spells.created_items(), weights)
    items = [item for item in every_item
             if (kept is None or item.entry in kept)
             and weights.in_scope(item) and weights.calibrates(item) and not damage_procs(item, spells)
             and not stat_procs(item, spells, durations, {}, weights) and not fixed_stats(item, spells, weights)
             and not damage_shields(item, spells)]
    calibrated = calibrate(items, curves, weights)
    save_scales(arguments.out, calibrated)
    print('%d budget scale curves written to %s' % (len(calibrated), arguments.out))
    return 0


def main(argv=None):
    arguments = parser().parse_args(argv)
    if arguments.command == 'calibrate':
        return run_calibration(arguments)
    if arguments.command == 'expansion-names':
        return run_expansion_names(arguments)
    weights, curves, rows = analyse(arguments)
    if arguments.report:
        write_report(arguments.report, weights, rows)
    if arguments.special:
        count, reasons = write_special(arguments.special, weights, rows, Path(arguments.dbc) / 'Spell.dbc')
        print('%d special items written to %s' % (count, arguments.special))
        for reason, number_of_items in sorted(reasons.items(), key=lambda entry: -entry[1]):
            print('  %-36s %d' % (reason, number_of_items))
    if arguments.procs:
        count = write_procs(arguments.procs, weights, rows, Path(arguments.dbc) / 'Spell.dbc')
        print('%d damage proc spells written to %s' % (count, arguments.procs))
    if arguments.command == 'generate':
        restore = read_sql_entries(arguments.restore_from)
        items = {item.entry: item for item in read_items(arguments.items)} if restore else None
        written = write_sql(arguments.sql, rows, restore, items)
        print('%d UPDATE statements written to %s' % (written, arguments.sql))
    print(summary(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
