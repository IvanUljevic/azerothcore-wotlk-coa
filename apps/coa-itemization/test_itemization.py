import csv
from pathlib import Path
import struct
import tempfile
import unittest

import itemization
from itemization import (BudgetCurve, Item, Weights, classify, load_map_types, load_rand_prop_points,
                         read_items, read_sources, rebalance, slot_group, spend, update_statement)


CHEST = 'head_chest_legs_2h'
SHOULDER = 'shoulder_hands_feet_waist'
ONE_HAND = 'one_hand_weapon'


def linear_curve():
    return BudgetCurve({level: float(level) for level in range(1, 301)}, window=5)


def item(entry=1, quality=4, inventory_type=5, item_level=61, stats=((4, 20), (7, 15)), **extra):
    fields = dict(entry=entry, name='Sample Item', quality=quality, item_class=4, subclass=4,
                  inventory_type=inventory_type, item_level=item_level, stats=tuple(stats))
    fields.update(extra)
    return Item(**fields)


def write_dbc(path, rows, fields, strings=b'\0'):
    size = fields * 4
    body = b''.join(struct.pack('<%dI' % fields, *row) for row in rows)
    path.write_bytes(struct.pack('<4s4I', b'WDBC', len(rows), fields, size, len(strings)) + body + strings)


class SpendTests(unittest.TestCase):
    def setUp(self):
        self.weights = Weights.load()
        self.weights.exponent = 1.7095

    def test_two_equal_suffix_stats_fill_the_budget(self):
        self.assertAlmostEqual(spend([(3, 6666), (4, 6666)], self.weights), 10000, delta=10)

    def test_three_equal_suffix_stats_fill_the_budget(self):
        self.assertAlmostEqual(spend([(3, 5259), (4, 5259), (32, 5259)], self.weights), 10000, delta=10)

    def test_stamina_spell_power_and_attack_power_costs_match_suffixes(self):
        self.assertAlmostEqual(spend([(7, 7889)], self.weights), 5259, delta=5)
        self.assertAlmostEqual(spend([(45, 6153)], self.weights), 6153 * 0.83, places=6)
        self.assertAlmostEqual(spend([(38, 10518)], self.weights), 5259, delta=1)
        self.assertAlmostEqual(spend([(43, 2104)], self.weights), 5259, delta=2)

    def test_spend_is_homogeneous(self):
        stats = [(4, 13), (7, 9), (32, 5)]
        doubled = [(stat, value * 2) for stat, value in stats]
        self.assertAlmostEqual(spend(doubled, self.weights), 2 * spend(stats, self.weights))

    def test_unknown_stat_is_rejected(self):
        with self.assertRaises(KeyError):
            spend([(2, 50)], self.weights)

    def test_health_and_mana_have_their_own_weights(self):
        self.assertAlmostEqual(spend([(1, 100)], self.weights), 9.0)
        self.assertAlmostEqual(spend([(0, 100)], self.weights), 7.0)


class CurveTests(unittest.TestCase):
    def test_linear_points_stay_linear(self):
        curve = linear_curve()
        for level in (10, 60.25, 61, 140.5):
            self.assertAlmostEqual(curve.at(level), level, places=6)
            self.assertAlmostEqual(curve.level_for(level), level, places=4)

    def test_plateaus_are_smoothed_and_monotone(self):
        raw = {level: float(41 + (level - 55) * 2 // 3) for level in range(1, 301)}
        curve = BudgetCurve(raw, window=5)
        values = [curve.at(level) for level in range(50, 90)]
        self.assertEqual(values, sorted(values))
        self.assertLess(curve.at(56), curve.at(57))
        for level in range(55, 90):
            self.assertLess(abs(curve.at(level) - raw[level]), 1.0)

    def test_inverse_round_trips(self):
        raw = {level: float(level * level // 40 + 3) for level in range(1, 301)}
        curve = BudgetCurve(raw, window=5)
        for level in (58.3, 61.0, 66.75):
            self.assertAlmostEqual(curve.level_for(curve.at(level)), level, places=3)


class SlotGroupTests(unittest.TestCase):
    def test_slot_modifiers_follow_the_stat_weight_sheet(self):
        weights = Weights.load()
        expected = {1: 1.0, 5: 1.0, 7: 1.0, 17: 1.0, 20: 1.0, 3: 0.75, 6: 0.75, 8: 0.75, 10: 0.75, 12: 0.7,
                    2: 0.55, 9: 0.55, 11: 0.55, 14: 0.55, 16: 0.55, 23: 0.55, 13: 0.425, 21: 0.425, 22: 0.425,
                    15: 0.32, 25: 0.32, 26: 0.32}
        for inventory_type, modifier in expected.items():
            self.assertEqual(weights.slot_modifiers[slot_group(inventory_type)], modifier, inventory_type)

    def test_relic_and_unknown_slots_have_no_group(self):
        self.assertIsNone(slot_group(28))
        self.assertIsNone(slot_group(19))

    def test_item_level_budget_is_the_item_level_times_the_slot_modifier(self):
        weights = Weights.load()
        self.assertTrue(weights.budget_from_item_level)
        table = {level: 40 + level for level in range(1, 301)}
        points = {('epic', 0): table, ('rare', 0): table, ('uncommon', 0): table}
        curves = itemization.build_curves(points, weights)
        for slot, modifier in weights.slot_modifiers.items():
            self.assertAlmostEqual(curves[('epic', slot)].at(60), 60 * modifier, places=6)
            self.assertAlmostEqual(curves[('rare', slot)].at(60), 60 * modifier * 0.885, places=6)
            self.assertAlmostEqual(curves[('uncommon', slot)].at(60), 60 * modifier * 0.765, places=6)

    def test_every_slot_budget_is_the_full_budget_times_its_modifier(self):
        weights = Weights.load()
        weights.budget_from_item_level = False
        full = {level: 40 + level for level in range(1, 301)}
        points = {('epic', 0): full, ('epic', 1): {level: 1 for level in range(1, 301)}}
        curves = itemization.build_curves(points, weights)
        self.assertEqual(set(curves), {('epic', slot) for slot in weights.slot_modifiers})
        for slot, modifier in weights.slot_modifiers.items():
            self.assertAlmostEqual(curves[('epic', slot)].at(60), 100 * modifier, places=6)


class ClassifyTests(unittest.TestCase):
    MAP_TYPES = {0: 0, 33: 1, 409: 2}

    def test_raid_wins_over_dungeon(self):
        self.assertEqual(classify([(33, 0, 'creature'), (409, 2, 'creature')], self.MAP_TYPES), 'raid')

    def test_dungeon_only(self):
        self.assertEqual(classify([(33, 1, 'dungeon_variant')], self.MAP_TYPES), 'dungeon')

    def test_untraced_items_fall_back_to_their_family(self):
        weights = Weights.load()
        cases = {'@Mythic 12@x': 'dungeon', '@Mythic@x': 'dungeon', '@Heroic Dungeon: Gundrak@': 'dungeon',
                 '@Ascended Raid@x': 'raid', '@Mythic Molten Core@': 'raid', '@Heroic Raid@': 'raid',
                 "@Heroic Temple of Ahn'Qiraj@": 'raid', '@Masterwork@': 'other', '': 'other'}
        for description, expected in cases.items():
            rule = itemization.rule_for(item(description=description), [], self.MAP_TYPES, weights)
            self.assertEqual(rule, expected, description)

    def test_loot_source_wins_over_the_family(self):
        weights = Weights.load()
        dungeon_tagged = item(description='@Heroic Dungeon@')
        self.assertEqual(itemization.rule_for(dungeon_tagged, [(409, 0, 'creature')], self.MAP_TYPES, weights),
                         'raid')
        self.assertEqual(itemization.rule_for(dungeon_tagged, [(0, 0, 'creature')], self.MAP_TYPES, weights),
                         'dungeon')

    def test_world_or_untraced_items_are_other(self):
        self.assertEqual(classify([(0, 0, 'creature')], self.MAP_TYPES), 'other')
        self.assertEqual(classify([], self.MAP_TYPES), 'other')
        self.assertEqual(classify([(9999, 0, 'creature')], self.MAP_TYPES), 'other')


class RebalanceTests(unittest.TestCase):
    def setUp(self):
        self.weights = Weights.load()
        self.curves = {('epic', CHEST): linear_curve(), ('epic', SHOULDER): linear_curve(),
                       ('rare', CHEST): linear_curve()}

    def offset(self, result, source_item):
        return result.after - source_item.item_level

    def assert_inside(self, result, source_item, rule):
        low, high = self.weights.window(rule, source_item.item_level)
        self.assertGreaterEqual(self.offset(result, source_item), low - 1e-9)
        self.assertLessEqual(self.offset(result, source_item), high + 1e-9)

    def test_windows_are_percentages_of_the_item_level(self):
        self.assertEqual(self.weights.window('dungeon', 100), (-6.0, 4.0))
        self.assertEqual(self.weights.window('raid', 100), (-4.0, 6.0))
        self.assertEqual(self.weights.window('other', 100), (-4.0, 6.0))

    def test_dungeon_item_below_window_is_raised_into_it(self):
        source_item = item(stats=((4, 30), (7, 20)))
        result = rebalance(source_item, 'dungeon', self.curves, self.weights)
        self.assertEqual(result.status, 'rebalanced')
        self.assertLess(result.before, 61 * 0.95)
        self.assert_inside(result, source_item, 'dungeon')

    def test_dungeon_item_above_window_is_lowered_into_it(self):
        source_item = item(stats=((4, 60), (7, 45)))
        result = rebalance(source_item, 'dungeon', self.curves, self.weights)
        self.assertEqual(result.status, 'rebalanced')
        self.assertGreater(result.before, 61 * 1.03)
        self.assert_inside(result, source_item, 'dungeon')

    def test_item_inside_both_windows_is_unchanged(self):
        stats = ((4, 40), (7, 30))
        source_item = item(stats=stats)
        for rule in ('dungeon', 'raid', 'other'):
            result = rebalance(source_item, rule, self.curves, self.weights)
            self.assertEqual(result.status, 'unchanged')
            self.assertEqual(result.stats, stats)

    def test_raid_window_starts_higher_than_the_dungeon_window(self):
        source_item = item(stats=((4, 58),))
        self.assertEqual(rebalance(source_item, 'dungeon', self.curves, self.weights).status, 'unchanged')
        raid = rebalance(source_item, 'raid', self.curves, self.weights)
        self.assertEqual(raid.status, 'rebalanced')
        self.assert_inside(raid, source_item, 'raid')

    def test_both_rules_keep_the_stat_ratio(self):
        source_item = item(stats=((4, 7), (7, 3), (32, 2)))
        for rule in ('dungeon', 'raid'):
            result = rebalance(source_item, rule, self.curves, self.weights)
            self.assertEqual(result.status, 'rebalanced')
            self.assert_inside(result, source_item, rule)
            self.assertLess(result.ratio_error, 0.02)

    def test_coarse_items_take_the_closest_value_below_the_window(self):
        coarse = {('epic', CHEST): BudgetCurve({level: 0.02 * level for level in range(1, 301)}, window=5)}
        source_item = item(stats=((4, 30),))
        result = rebalance(source_item, 'dungeon', coarse, self.weights)
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual(result.stats, ((4, 1),))
        self.assertIn('below_window', result.flags)
        self.assertLess(self.offset(result, source_item), -0.05 * 61)

    def test_required_level_scope(self):
        self.assertTrue(self.weights.in_scope(item(required_level=60)))
        self.assertTrue(self.weights.in_scope(item(required_level=55)))
        self.assertFalse(self.weights.in_scope(item(required_level=54, item_level=62)))
        self.assertFalse(self.weights.in_scope(item(required_level=61)))

    def test_relics_leave_the_scope(self):
        self.assertFalse(self.weights.in_scope(item(required_level=60, inventory_type=28)))

    def test_rebalanced_stats_keep_their_types_and_never_vanish(self):
        source_item = item(stats=((4, 120), (7, 2), (32, 1)))
        result = rebalance(source_item, 'dungeon', self.curves, self.weights)
        self.assertEqual([stat for stat, _ in result.stats], [4, 7, 32])
        self.assertTrue(all(value >= 1 for _, value in result.stats))

    def test_skips(self):
        cases = {
            'legendary': item(quality=5),
            'slot': item(inventory_type=28),
            'random_stats': item(random_suffix=12),
            'scaling_distribution': item(scaling_distribution=3),
            'excluded_family': item(description='@QA@ Forged'),
            'unknown_stat': item(stats=((4, 20), (2, 50))),
            'no_stats': item(stats=()),
            'no_budget': item(quality=3, inventory_type=1),
            'beyond_budget_table': item(item_level=300),
        }
        curves = {('epic', CHEST): linear_curve()}
        for reason, source_item in cases.items():
            result = rebalance(source_item, 'dungeon', curves, self.weights)
            self.assertEqual(result.status, 'skipped:' + reason, reason)
            self.assertEqual(result.stats, source_item.stats)

    def test_flags_report_effects_outside_the_budget(self):
        source_item = item(inventory_type=21, item_class=2, stats=((45, 40), (5, 10)), sockets=(2, 0, 0),
                           equip_spells=(18384, 101638), proc_spells=(16408,), use_spells=(23723,), item_set=5)
        result = rebalance(source_item, 'raid', {('epic', ONE_HAND): linear_curve()}, self.weights)
        self.assertEqual(set(result.flags) - {'below_window'},
                         {'sockets', 'equip_effects', 'proc_spells', 'on_use', 'item_set',
                          'caster_weapon_spell_power'})

    def test_power_markers_are_not_equip_effects(self):
        marked = item(equip_spells=(101638, 101725))
        self.assertEqual(itemization.equip_effects(marked), ())
        self.assertNotIn('equip_effects', itemization.flags_for(marked, self.weights))


class LadderTests(unittest.TestCase):
    def setUp(self):
        self.weights = Weights.load()
        self.curves = {('epic', CHEST): linear_curve()}

    def test_weaker_higher_copy_is_raised_to_the_lower_copy(self):
        normal = item(entry=1, item_level=60, stats=((4, 100), (7, 30)))
        heroic = item(entry=2, item_level=61, stats=((4, 110), (7, 33)), description='@Heroic Dungeon@')
        normal_result = itemization.Result('rebalanced', ((4, 60), (7, 18)))
        heroic_result = itemization.Result('rebalanced', ((4, 50), (7, 15)))
        raised = itemization.fix_ladders([(heroic, heroic_result), (normal, normal_result)], self.curves,
                                         self.weights)
        self.assertEqual(raised, 1)
        self.assertIn('ladder_raised', heroic_result.flags)
        self.assertGreaterEqual(spend(heroic_result.stats, self.weights),
                                spend(normal_result.stats, self.weights))
        self.assertEqual([stat for stat, _ in heroic_result.stats], [4, 7])
        self.assertNotIn('ladder_raised', normal_result.flags)

    def test_harder_copy_with_bonus_armor_keeps_at_least_the_lower_copy_stats(self):
        normal = item(entry=1, item_level=64, stats=((4, 40), (7, 30)), description='@Mythic Dungeon@')
        keystone = item(entry=2, item_level=65, stats=((4, 41), (7, 31)), bonus_armor=300, description='@Mythic 1@')
        normal_result = itemization.Result('rebalanced', ((4, 40), (7, 30)))
        keystone_result = itemization.Result('rebalanced', ((4, 25), (7, 19)), proc_stats=((50, 300.0),))
        itemization.fix_ladders([(normal, normal_result), (keystone, keystone_result)], self.curves, self.weights)
        self.assertIn('ladder_raised', keystone_result.flags)
        self.assertGreaterEqual(spend(keystone_result.stats, self.weights), spend(normal_result.stats, self.weights))

    def test_keystones_at_the_same_item_level_stay_in_order(self):
        second = item(entry=2, item_level=66, stats=((4, 100),), description='@Mythic 2@')
        third = item(entry=3, item_level=66, stats=((4, 102),), description='@|cFF00FF00Mythic 3|r@')
        second_result = itemization.Result('unchanged', ((4, 100),))
        third_result = itemization.Result('rebalanced', ((4, 95),))
        raised = itemization.fix_ladders([(third, third_result), (second, second_result)], self.curves, self.weights)
        self.assertEqual(raised, 1)
        self.assertGreaterEqual(third_result.stats[0][1], 100)

    def test_difficulty_ranks(self):
        rank = itemization.difficulty_rank
        self.assertEqual([rank(item(description=tag)) for tag in
                          ('', '@Heroic Dungeon@', '@Mythic@', '@Mythic 0@', '@Mythic 40@', '@Heroic Molten Core@',
                           '@Ascended Naxxramas@', '@Molten Core Mythic@')],
                         [0, 1, 2, 2, 42, 1, 3, 2])

    def test_designed_inversions_and_other_items_are_left_alone(self):
        normal = item(entry=1, item_level=60, stats=((4, 100),))
        weaker_by_design = item(entry=2, item_level=61, stats=((4, 90),))
        other_slot = item(entry=3, item_level=62, inventory_type=7, stats=((4, 10),))
        results = [itemization.Result('rebalanced', ((4, 60),)), itemization.Result('rebalanced', ((4, 50),)),
                   itemization.Result('rebalanced', ((4, 5),))]
        pairs = list(zip((normal, weaker_by_design, other_slot), results))
        self.assertEqual(itemization.fix_ladders(pairs, self.curves, self.weights), 0)
        self.assertEqual([result.stats for result in results], [((4, 60),), ((4, 50),), ((4, 5),)])


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_heidisql_semicolon_export_with_bom(self):
        header = ['entry', 'name', 'Quality', 'class', 'subclass', 'InventoryType', 'ItemLevel']
        for index in range(1, 11):
            header += ['stat_type%d' % index, 'stat_value%d' % index]
        header += ['ScalingStatDistribution', 'spellid_1', 'spelltrigger_1', 'spellid_2', 'spelltrigger_2',
                   'socketColor_1', 'socketColor_2', 'socketColor_3', 'RandomProperty', 'RandomSuffix', 'itemset',
                   'description']
        values = ['19019', '"Thunderfury; Blessed Blade"', '5', '2', '7', '13', '80']
        values += ['3', '5', '7', '8'] + ['0', '0'] * 8
        values += ['0', '21992', '2', '0', '0', '0', '0', '0', '0', '0', '0', 'NULL']
        path = self.root / 'items.csv'
        path.write_text(';'.join(header) + '\n' + ';'.join(values) + '\n', encoding='utf-8-sig')
        items = read_items(path)
        self.assertEqual(len(items), 1)
        parsed = items[0]
        self.assertEqual(parsed.name, 'Thunderfury; Blessed Blade')
        self.assertEqual(parsed.stats, ((3, 5), (7, 8)))
        self.assertEqual(parsed.equip_spells, ())
        self.assertEqual(parsed.description, '')

    def test_unquoted_commas_in_name_and_description(self):
        header = ['entry', 'name', 'Quality', 'class', 'subclass', 'InventoryType', 'ItemLevel', 'stat_type1',
                  'stat_value1', 'description']
        lines = ['253634,Dakrya, Hand of the Second Eidolon,3,2,6,17,57,38,60,I screamed, but no one answered',
                 'I wept but no "tears" came', '254000,Plain Blade,3,2,7,13,58,4,9,NULL']
        path = self.root / 'items.csv'
        path.write_text(','.join(header) + '\n' + '\n'.join(lines) + '\n', encoding='utf-8')
        parsed, plain = read_items(path)
        self.assertEqual(parsed.name, 'Dakrya, Hand of the Second Eidolon')
        self.assertEqual((parsed.quality, parsed.inventory_type, parsed.item_level), (3, 17, 57))
        self.assertEqual(parsed.stats, ((38, 60),))
        self.assertEqual(parsed.description, 'I screamed, but no one answered\nI wept but no "tears" came')
        self.assertEqual((plain.entry, plain.stats, plain.description), (254000, ((4, 9),), ''))

    def test_sources_csv(self):
        path = self.root / 'sources.csv'
        path.write_text('entry,map,difficulty,source\n10,409,2,creature\n10,33,1,dungeon_variant\n', encoding='utf-8')
        self.assertEqual(read_sources(path), {10: [(409, 2, 'creature'), (33, 1, 'dungeon_variant')]})

    def test_rand_prop_points_and_map_dbc(self):
        rpp = self.root / 'RandPropPoints.dbc'
        write_dbc(rpp, [[60, 44, 33, 25, 18, 14, 34, 26, 19, 15, 11, 26, 20, 15, 11, 8]], 16)
        points = load_rand_prop_points(rpp)
        self.assertEqual(points[('epic', 0)][60], 44)
        self.assertEqual(points[('rare', 4)][60], 11)
        self.assertEqual(points[('uncommon', 2)][60], 15)
        maps = self.root / 'Map.dbc'
        write_dbc(maps, [[409, 0, 2] + [0] * 63, [33, 0, 1] + [0] * 63], 66)
        self.assertEqual(load_map_types(maps), {409: 2, 33: 1})

    def test_captured_item_stats_at_the_item_level(self):
        path = self.root / 'ItemStat.dbc'
        row = [1, 720, 58, 4, 10, 7, 8] + [0] * 16 + [0] * 16
        other_level = [2, 720, 60, 4, 11, 7, 9] + [0] * 16 + [0] * 16
        write_dbc(path, [row, other_level], 39)
        self.assertEqual(itemization.load_captured(path, {720: 58}), {720: ((4, 10), (7, 8))})
        self.assertEqual(itemization.load_captured(path, {999: 58}), {})

    def write_spells(self):
        strings = b'\0Thunderfury\0Blasts your enemy  with lightning.\0Vigor\0Increases stamina.\0'
        records = []
        for spell, name, text in ((21992, 1, 13), (18384, 48, 54)):
            record = bytearray(936)
            struct.pack_into('<I', record, 0, spell)
            struct.pack_into('<I', record, 544, name)
            struct.pack_into('<I', record, 680, text)
            records.append(bytes(record))
        path = self.root / 'Spell.dbc'
        path.write_bytes(struct.pack('<4s4I', b'WDBC', 2, 234, 936, len(strings)) + b''.join(records) + strings)
        return path

    def test_spell_texts(self):
        texts = itemization.load_spell_texts(self.write_spells(), {21992, 5})
        self.assertEqual(texts, {21992: ('Thunderfury', 'Blasts your enemy with lightning.')})

    def test_special_items_list(self):
        weights = Weights.load()
        proc = item(entry=1, proc_spells=(21992,), equip_spells=(18384, 101638), use_spells=(18384,))
        plain = item(entry=2, sockets=(2, 0, 0), item_set=5)
        relic = item(entry=3, inventory_type=28)
        forged = item(entry=4, description='@QA@', proc_spells=(21992,))
        results = (
            (proc, itemization.Result('rebalanced', proc.stats, flags=['proc_spells', 'equip_effects', 'on_use'])),
            (plain, itemization.Result('unchanged', plain.stats, flags=['sockets', 'item_set'])),
            (relic, itemization.Result('skipped:slot', relic.stats)),
            (forged, itemization.Result('skipped:excluded_family', forged.stats)))
        rows = [(source_item, 'raid', result, None, None, 1.0) for source_item, result in results]
        path = self.root / 'special.csv'
        count, reasons = itemization.write_special(path, weights, rows, self.write_spells())
        self.assertEqual(count, 2)
        self.assertEqual(reasons, {'proc_spells': 1, 'equip_effects': 1, 'on_use': 1, 'skipped:slot': 1})
        with path.open(encoding='utf-8-sig', newline='') as handle:
            written = list(csv.DictReader(handle, delimiter=';'))
        self.assertEqual([row['entry'] for row in written], ['1', '3'])
        self.assertEqual(written[0]['procs'], '21992 Thunderfury: Blasts your enemy with lightning.')
        self.assertEqual(written[0]['equip_effects'], '18384 Vigor: Increases stamina.')
        self.assertEqual(written[0]['on_use'], '18384 Vigor: Increases stamina.')

    def test_on_use_spells_are_read(self):
        header = ['entry', 'name', 'Quality', 'class', 'subclass', 'InventoryType', 'ItemLevel', 'spellid_1',
                  'spelltrigger_1', 'spellid_2', 'spelltrigger_2', 'description']
        path = self.root / 'items.csv'
        path.write_text(','.join(header) + '\n11,Trinket,4,4,0,12,60,23723,0,101638,1,NULL\n', encoding='utf-8')
        parsed = read_items(path)[0]
        self.assertEqual((parsed.use_spells, parsed.equip_spells), ((23723,), (101638,)))

    def test_update_statement_writes_every_stat_value_in_its_own_slot(self):
        source_item = item(entry=12345, stats=((4, 20), (7, 15), (35, 14)), slots=(1, 2, 10))
        statement = update_statement(source_item, ((4, 22), (7, 15), (35, 14)))
        expected = ', '.join('`stat_value%d` = %d' % (slot, value) for slot, value in
                             ((1, 22), (2, 15), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (8, 0), (9, 0), (10, 14)))
        self.assertEqual(statement, 'UPDATE `item_template` SET %s WHERE `entry` = 12345;' % expected)

    def test_items_read_keep_their_stat_slots(self):
        header = ['entry', 'name', 'Quality', 'class', 'subclass', 'InventoryType', 'ItemLevel']
        for index in range(1, 11):
            header += ['stat_type%d' % index, 'stat_value%d' % index]
        values = ['1', 'Gap Helm', '4', '4', '4', '1', '60', '7', '16', '6', '15'] + ['0', '0'] * 7 + ['35', '14']
        path = self.root / 'gaps.csv'
        path.write_text(','.join(header) + '\n' + ','.join(values) + '\n', encoding='utf-8')
        parsed = read_items(path)[0]
        self.assertEqual((parsed.stats, parsed.slots), (((7, 16), (6, 15), (35, 14)), (1, 2, 10)))

    def test_previously_applied_entries_that_are_no_longer_edited_are_restored(self):
        kept = item(entry=1, stats=((4, 20),))
        dropped = item(entry=2, stats=((4, 30), (7, 10)), slots=(1, 3))
        rows = [(kept, 'other', itemization.Result('rebalanced', ((4, 25),), 50.0, 61.0), None, None, 1.0),
                (dropped, 'other', itemization.Result('unchanged', dropped.stats), None, None, 1.0)]
        sql_path = self.root / 'rebalance.sql'
        self.assertEqual(itemization.write_sql(sql_path, rows, {1, 2}, {1: kept, 2: dropped}), 2)
        text = sql_path.read_text(encoding='utf-8')
        self.assertIn('`stat_value1` = 25, `stat_value2` = 0', text)
        self.assertIn('`stat_value1` = 30, `stat_value2` = 0, `stat_value3` = 10', text)
        self.assertEqual(itemization.read_sql_entries(sql_path), {1, 2})


BLOODFORGED = '@|cFFCC0000Bloodforged|r@I screamed'


class FamilyTests(unittest.TestCase):
    def test_family_tags(self):
        self.assertEqual(itemization.family(item(description='@Mythic 12@The Path of the Protector')), 'Mythic N')
        self.assertEqual(itemization.family(item(description=BLOODFORGED)), 'Bloodforged')
        self.assertEqual(itemization.family(item(description='@Heroic Molten Core@')), 'Heroic Molten Core')
        self.assertEqual(itemization.family(item(description='')), 'base')
        self.assertEqual(itemization.family(item(description='Flavour text only')), 'base')

    def test_negative_stats_raise_the_budget_of_the_other_stats(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        light = rebalance(item(stats=((4, 20), (7, -10))), 'dungeon', curves, weights)
        heavy = rebalance(item(stats=((4, 20), (7, -20))), 'dungeon', curves, weights)
        self.assertEqual(light.status, 'rebalanced')
        self.assertEqual(light.stats, ((4, 68), (7, -10)))
        self.assertAlmostEqual(light.after, 68 - 10 * weights.stats[7], places=3)
        self.assertEqual(heavy.stats[1], (7, -20))
        self.assertGreater(heavy.stats[0][1], light.stats[0][1])
        self.assertAlmostEqual(itemization.cost(((4, 68), (7, -10)), weights), 68 - 10 * weights.stats[7])
        self.assertEqual(rebalance(item(stats=((7, -10),)), 'dungeon', curves, weights).status, 'skipped:no_stats')

    def test_placeholder_and_test_items_leave_the_scope(self):
        weights = Weights.load()
        for name in ('Naxxramas Polearm [PH]', 'Nax PH Crit Plate Shoulders', 'UNUSEDBoots of Fright', 'TEST 130 Chest',
                     'Deprecated Stormrage Boots', 'PLACEHOLDER CAPE', 'GREY QA TEST AMULET'):
            self.assertFalse(weights.in_scope(item(name=name, required_level=60)), name)
        for name in ('Gloves of the Old Gods', 'Phoenix Helm', 'Testament of Hope'):
            self.assertTrue(weights.in_scope(item(name=name, required_level=60)), name)

    def test_a_dominant_stat_is_capped_before_the_item_is_scaled(self):
        weights = Weights.load()
        curves = {('epic', ONE_HAND): linear_curve()}
        tankard = item(item_class=2, inventory_type=13, item_level=15, stats=((7, 8), (32, 14), (36, 9), (43, 31)))
        result = rebalance(tankard, 'dungeon', curves, weights)
        self.assertIn('outlier_cap', result.flags)
        values = dict(result.stats)
        self.assertGreater(values[32], values[43])
        self.assertGreater(result.before, 15 * 2)
        low, high = weights.window('dungeon', 15)
        self.assertTrue(15 + low <= result.after <= 15 + high)

    def test_an_outlier_cut_never_leaves_the_stat_at_one(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        result = rebalance(item(stats=((7, 94), (43, 60))), 'dungeon', curves, weights)
        self.assertNotIn('outlier_stat', result.flags)
        self.assertGreater(dict(result.stats)[43], 1)

    def test_manual_adjustments_are_added_last(self):
        weights = Weights.load()
        weights.manual_adjustments = {1: ((7, 1), (32, 2))}
        source = item(entry=1, stats=((7, 10), (32, 10)))
        rows = [(source, 'other', itemization.Result('rebalanced', ((7, 12), (32, 9))), None, None, 1.0)]
        self.assertEqual(itemization.apply_manual_adjustments(rows, weights), 1)
        self.assertEqual(rows[0][2].stats, ((7, 13), (32, 11)))

    def test_slot_modifiers_hold_when_calibration_uses_every_slot(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve(), ('epic', 'trinket'): BudgetCurve(
            {level: level * 0.7 for level in range(1, 301)}, 0)}
        scales = {'shared|epic|*': {'scales': {'61': 1.0}}, 'shared|epic|trinket': {'scales': {'61': 0.5}}}
        targets = itemization.target_curves(curves, scales, weights)
        self.assertAlmostEqual(targets[('shared', 'epic', 'trinket')].at(61), 61 * 0.7, places=3)
        weights.slot_modifiers_fixed = False
        targets = itemization.target_curves(curves, scales, weights)
        self.assertAlmostEqual(targets[('shared', 'epic', 'trinket')].at(61), 61 * 0.35, places=3)

    def test_a_single_outlier_stat_takes_the_whole_cut(self):
        weights = Weights.load()
        curves = {('epic', ONE_HAND): linear_curve()}
        claws = item(item_class=2, subclass=13, inventory_type=22, stats=((3, 4), (31, 279)))
        result = rebalance(claws, 'dungeon', curves, weights)
        self.assertIn('outlier_stat', result.flags)
        self.assertEqual(result.stats[0], (3, 4))
        low, high = weights.window('dungeon', 61)
        self.assertTrue(61 + low <= result.after <= 61 + high)
        plain = rebalance(item(stats=((4, 40), (7, 30))), 'dungeon', {('epic', CHEST): linear_curve()}, weights)
        self.assertNotIn('outlier_stat', plain.flags)

    def test_one_hand_spell_power_comes_down_first(self):
        weights = Weights.load()
        curves = {('epic', ONE_HAND): linear_curve()}
        blade = item(item_class=2, subclass=15, inventory_type=13, item_level=78, stats=((7, 19), (45, 169), (32, 14)))
        result = rebalance(blade, 'raid', curves, weights)
        self.assertIn('outlier_stat', result.flags)
        self.assertEqual((result.stats[0], result.stats[2]), ((7, 19), (32, 14)))
        self.assertLess(result.stats[1][1], 169)

    def test_trinket_stamina_costs_a_full_point(self):
        weights = Weights.load()
        self.assertEqual(weights.for_item(item(inventory_type=12)).stats[7], 1.0)
        self.assertAlmostEqual(weights.for_item(item()).stats[7], 0.6667)

    def test_items_without_a_source_or_a_collectable_copy_are_left_out(self):
        weights = Weights.load()
        items = [item(entry=1, name='Helm'), item(entry=2, name='Helm', description='@Heroic Dungeon@'),
                 item(entry=3, name='Bloodforged Helm', description=BLOODFORGED), item(entry=4, name='Lost Helm'),
                 item(entry=5, name='Forged Helm'), item(entry=6, name='Helm', inventory_type=1)]
        self.assertEqual(itemization.collectable(items, {1}, {5}, weights), {1, 2, 3, 5})
        path = Path(tempfile.mkdtemp()) / 'collectable.csv'
        path.write_text('entry,sources\n1,creature\n7,"quest,vendor"\n', encoding='utf-8')
        self.assertEqual(itemization.read_collectable(path), {1, 7})

    def test_items_handed_out_by_systems_without_a_table_stay_collectable(self):
        weights = Weights.load()
        items = [item(entry=10, name='Forged Lens', description='@Worldforged@'),
                 item(entry=11, name='Green Boots', quality=2),
                 item(entry=12, name="Warlord's Plate Helm"),
                 item(entry=13, name='Ashen Verdict', description='@Fabled@'),
                 item(entry=15026, name='Living Blood Gem', inventory_type=12),
                 item(entry=14, name='Living Blood Gem', inventory_type=12, description='@Heroic Raid@'),
                 item(entry=15, name='Orphan Breastplate')]
        self.assertIn(15026, weights.raid_gear_entries)
        self.assertEqual(itemization.collectable(items, set(), set(), weights), {10, 11, 12, 13, 15026, 14})

    def test_excluded_family_is_skipped(self):
        result = rebalance(item(description='@QA@ Forged'), 'dungeon', {('epic', CHEST): linear_curve()},
                           Weights.load())
        self.assertEqual(result.status, 'skipped:excluded_family')

    def test_bloodforged_resilience_counts_in_the_budget(self):
        weights = Weights.load()
        weights.excluded_families = ('Worldforged',)
        curves = {('epic', CHEST): linear_curve()}
        plain = rebalance(item(stats=((4, 30), (7, 20))), 'dungeon', curves, weights)
        forged = rebalance(item(stats=((4, 30), (7, 20), (35, 14)), description=BLOODFORGED), 'dungeon', curves,
                           weights)
        self.assertEqual(forged.status, 'rebalanced')
        self.assertEqual(itemization.bonus_for(item(description=BLOODFORGED), weights), set())
        self.assertAlmostEqual(itemization.cost(forged.stats, weights), itemization.cost(plain.stats, weights),
                               delta=1.0)
        self.assertLess(dict(forged.stats)[4], dict(plain.stats)[4])

    def test_bloodforged_copies_scaled_to_their_normal_value_when_not_exact(self):
        weights = Weights.load()
        weights.pvp_copy_exact = False
        curves = {('epic', CHEST): linear_curve()}
        normal = item(entry=10, name='Helm', stats=((4, 30), (7, 20)), equip_spells=(101638,))
        forged = item(entry=6000010, name='Bloodforged Helm', stats=((7, 18), (4, 25), (35, 14)),
                      equip_spells=(101721,), description=BLOODFORGED)
        other_level = item(entry=6000011, name='Bloodforged Helm', item_level=70, stats=((4, 30), (7, 20), (35, 9)),
                           description=BLOODFORGED)
        other_mix = item(entry=6000012, name='Bloodforged Helm', stats=((4, 30), (35, 9)), description=BLOODFORGED)
        rows = [(source, 'raid' if source is normal else 'other', rebalance(source, 'dungeon', curves, weights),
                 None, None, 1.0) for source in (normal, forged, other_level, other_mix)]
        rows, copied = itemization.apply_pvp_copies(rows, weights)
        self.assertEqual(copied, 1)
        normal_stats = dict(rows[0][2].stats)
        copy_stats = dict(rows[1][2].stats)
        self.assertEqual([stat for stat, _ in rows[1][2].stats], [7, 4, 35])
        self.assertAlmostEqual(itemization.cost(rows[1][2].stats, weights),
                               itemization.cost(rows[0][2].stats, weights), delta=1.0)
        self.assertLess(copy_stats[4], normal_stats[4])
        self.assertLess(copy_stats[35], 14)
        self.assertAlmostEqual(copy_stats[4] / copy_stats[7], normal_stats[4] / normal_stats[7], delta=0.1)
        self.assertEqual(rows[1][1], 'raid')
        self.assertIn('pvp_copy:10', rows[1][2].flags)
        self.assertAlmostEqual(rows[1][2].after, rows[0][2].after)
        self.assertNotIn('pvp_copy:10', rows[2][2].flags + rows[3][2].flags)
        self.assertEqual(rows[2][1], 'other')

    def test_legendary_copies_lose_their_resilience_too(self):
        result = itemization.Result('skipped:legendary', ())
        source = item(entry=6000010, name='Bloodforged Blade', stats=(), retyped=((10, 0),))
        itemization.mark_retyped([(source, 'other', result, None, None, 1.0)])
        self.assertEqual(result.status, 'rebalanced')

    def test_every_copy_mirrors_its_normal_even_when_the_normal_is_skipped(self):
        weights = Weights.load()
        normal = item(entry=10, name='Band', quality=3, stats=((5, 8), (32, 8)), export_stats=((5, 7), (32, 7)))
        copy = item(entry=6000010, name='Bloodforged Band', quality=3, stats=((5, 6), (32, 6)),
                    description=BLOODFORGED)
        rare = item(entry=11, name='Cowl', quality=3, stats=((5, 12),))
        epic_copy = item(entry=6000011, name='Bloodforged Cowl', stats=((5, 20),), description=BLOODFORGED)
        rows = [(normal, 'other', itemization.Result('skipped:random_stats', normal.stats), None, None, 1.0),
                (copy, 'other', itemization.Result('rebalanced', ((5, 5), (32, 5))), None, None, 1.0),
                (rare, 'other', itemization.Result('rebalanced', ((5, 10),)), None, None, 1.0),
                (epic_copy, 'other', itemization.Result('rebalanced', ((5, 14),)), None, None, 1.0)]
        itemization.sync_copies(rows, weights)
        self.assertEqual(rows[1][2].stats, normal.export_stats)
        self.assertIn('pvp_copy:10', rows[1][2].flags)
        self.assertEqual(rows[3][2].stats, ((5, 10),))

    def test_rank_bonuses_add_points_that_grow_with_item_level(self):
        weights = Weights.load()
        weights.rank_bonuses = {'Claw': {3: 3}}
        low = item(entry=1, name='Claw', item_level=65, stats=((3, 4),))
        high = item(entry=2, name='Claw', item_level=75, stats=((3, 5),))
        rows = [(low, 'raid', itemization.Result('rebalanced', ((3, 3),)), None, None, 1.0),
                (high, 'raid', itemization.Result('rebalanced', ((3, 4),)), None, None, 1.0)]
        self.assertEqual(itemization.apply_rank_bonuses(rows, weights), 2)
        self.assertEqual((rows[0][2].stats, rows[1][2].stats), (((3, 6),), ((3, 7),)))

    def test_bloodforged_copies_take_the_normal_stats_and_keep_their_resilience(self):
        weights = Weights.load()
        self.assertTrue(weights.pvp_copy_exact)
        curves = {('epic', CHEST): linear_curve()}
        normal = item(entry=10, name='Helm', stats=((4, 30), (7, 20)))
        forged = item(entry=6000010, name='Bloodforged Helm', stats=((7, 18), (4, 25), (35, 14)),
                      description=BLOODFORGED)
        rows = [(source, 'dungeon', rebalance(source, 'dungeon', curves, weights), None, None, 1.0)
                for source in (normal, forged)]
        rows, _ = itemization.apply_pvp_copies(rows, weights)
        normal_stats = dict(rows[0][2].stats)
        self.assertEqual(rows[1][2].stats, ((7, normal_stats[7]), (4, normal_stats[4]), (35, 14)))

    def test_copy_fit_keeps_stats_that_already_fit(self):
        weights = Weights.load()
        stats = ((4, 10), (35, 5))
        self.assertEqual(itemization.fit_copy(item(description=BLOODFORGED), stats, 20.0, weights), stats)
        self.assertEqual(itemization.fit_copy(item(description=BLOODFORGED), ((4, 27), (5, 26), (35, 14)), 53.0,
                                              weights), ((4, 21), (5, 21), (35, 11)))

    def test_bloodforged_items_with_only_resilience_stay_as_they_are(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        result = rebalance(item(stats=((35, 17),), description=BLOODFORGED), 'dungeon', curves, weights)
        self.assertEqual(result.status, 'skipped:no_stats')
        self.assertEqual(result.stats, ((35, 17),))

    def test_untagged_bloodforged_names_scale_their_resilience(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        named = item(name='Bloodforged Amulet', stats=((7, 14), (12, 8), (35, 12)))
        self.assertTrue(weights.is_pvp_copy(named))
        self.assertFalse(weights.calibrates(named))
        result = rebalance(named, 'dungeon', curves, weights)
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual([stat for stat, _ in result.stats], [7, 12, 35])
        self.assertAlmostEqual(result.stats[2][1] / result.stats[0][1], 12 / 14, delta=0.1)

    def test_copies_take_the_normal_spell_power_on_staves_too(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        normal = item(entry=40, name='Staff', item_class=2, subclass=10, inventory_type=17, stats=((5, 30), (45, 49)))
        forged = item(entry=6000040, name='Bloodforged Staff', item_class=2, subclass=10, inventory_type=17,
                      stats=((5, 26), (45, 42), (35, 16)), description=BLOODFORGED)
        rows = [(source, 'other', rebalance(source, 'dungeon', curves, weights), None, None, 1.0)
                for source in (normal, forged)]
        rows, copied = itemization.apply_pvp_copies(rows, weights)
        self.assertEqual(copied, 1)
        self.assertEqual(dict(rows[1][2].stats)[45], 49)
        self.assertEqual(dict(rows[1][2].stats)[35], 16)
        self.assertEqual(dict(rows[1][2].stats)[5], dict(rows[0][2].stats)[5])

    def test_copies_with_their_own_random_stats_stay_skipped(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        normal = item(entry=30, name='Skull', stats=((4, 30), (7, 20)))
        forged = item(entry=6000030, name='Bloodforged Skull', stats=((4, 25), (7, 18), (35, 8)), random_property=9400,
                      description=BLOODFORGED)
        rows = [(source, 'other', rebalance(source, 'dungeon', curves, weights), None, None, 1.0)
                for source in (normal, forged)]
        rows, copied = itemization.apply_pvp_copies(rows, weights)
        self.assertEqual(copied, 0)
        self.assertEqual(rows[1][2].status, 'skipped:random_stats')

    def test_pvp_set_copies_take_the_normal_resilience(self):
        weights = Weights.load()
        curves = {('epic', CHEST): linear_curve()}
        normal = item(entry=20, name='Felshroud Helm', stats=((5, 9), (7, 14), (35, 34)))
        forged = item(entry=6000020, name='Bloodforged Felshroud Helm', stats=((5, 8), (7, 12), (35, 17)),
                      description=BLOODFORGED)
        rows = [(source, 'other', rebalance(source, 'dungeon', curves, weights), None, None, 1.0)
                for source in (normal, forged)]
        rows, copied = itemization.apply_pvp_copies(rows, weights)
        self.assertEqual(copied, 1)
        normal_stats = dict(rows[0][2].stats)
        self.assertEqual(rows[1][2].stats, ((5, normal_stats[5]), (7, normal_stats[7]), (35, normal_stats[35])))


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.weights = Weights.load()
        self.weights.calibration_min_samples = 3
        self.curves = {('epic', CHEST): linear_curve(), ('epic', SHOULDER): linear_curve()}
        self.items = [item(entry=entry, stats=((4, strength),)) for entry, strength in ((1, 30), (2, 31), (3, 32))]
        self.items.append(item(entry=4, quality=5))

    def test_windowed_medians(self):
        samples = [(60, 1.0), (61, 2.0), (62, 3.0), (70, 10.0)]
        self.assertEqual(itemization.windowed_medians(samples, 1, 2), {60: 1.5, 61: 2.0, 62: 2.5})

    def test_shared_group_medians_around_each_item_level(self):
        calibrated = itemization.calibrate(self.items, self.curves, self.weights)
        self.assertEqual(set(calibrated), {'shared|epic|' + CHEST, 'shared|epic|*'})
        for entry in calibrated.values():
            self.assertEqual(entry['items'], 3)
            self.assertEqual(sorted(entry['scales']), [61])
            self.assertTrue(all(scale == round(31 / 61, 4) for scale in entry['scales'].values()))

    def test_upgrade_tiers_have_their_own_group(self):
        group = itemization.calibration_group
        self.assertEqual(group(item(description='@Superior@'), self.weights), 'upgrade')
        self.assertEqual(group(item(description='@Fabled@'), self.weights), 'upgrade')
        self.assertEqual(group(item(description='@Mythic 4@x'), self.weights), 'shared')
        self.assertEqual(group(item(description='@Heroic Molten Core@'), self.weights), 'shared')
        self.assertEqual(group(item(), self.weights), 'shared')

    def test_target_curve_moves_the_budget_and_falls_back_to_any_slot(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'budget_scale.json'
        itemization.save_scales(path, itemization.calibrate(self.items, self.curves, self.weights))
        targets = itemization.target_curves(self.curves, itemization.load_scales(path), self.weights)
        self.assertAlmostEqual(targets[('shared', 'epic', CHEST)].at(61), 61 * round(31 / 61, 4), places=6)
        self.assertAlmostEqual(targets[('shared', 'epic', SHOULDER)].at(61), 61 * round(31 / 61, 4), places=6)
        curves = dict(self.curves)
        curves.update(targets)
        typical = item(stats=((4, 31),))
        self.assertEqual(rebalance(typical, 'dungeon', curves, self.weights, group='shared').status, 'unchanged')
        self.assertEqual(rebalance(typical, 'dungeon', curves, self.weights).status, 'rebalanced')
        self.assertEqual(itemization.load_scales(path.with_name('missing.json')), {})

    def test_harder_copies_stay_stronger_when_the_scale_falls(self):
        raw = {('epic', CHEST): BudgetCurve({level: 10.0 * level for level in range(1, 301)}, window=5)}
        calibrated = {'shared|epic|*': {'items': 9, 'scales': {'60': 1.0, '61': 0.5, '62': 0.5}}}
        curves = dict(raw)
        curves.update(itemization.target_curves(raw, calibrated, self.weights))
        target = curves[('shared', 'epic', CHEST)]
        self.assertAlmostEqual(target.at(61) / target.at(60), 1.0 + self.weights.minimum_budget_growth)
        normal = rebalance(item(item_level=60, stats=((4, 200),)), 'dungeon', curves, self.weights, group='shared')
        heroic = rebalance(item(item_level=61, stats=((4, 200),)), 'dungeon', curves, self.weights, group='shared')
        self.assertEqual((normal.status, heroic.status), ('rebalanced', 'rebalanced'))
        self.assertGreater(spend(heroic.stats, self.weights), spend(normal.stats, self.weights))

    def test_main_hand_spell_power_stays_outside_the_budget(self):
        weapon = item(item_class=2, inventory_type=21, stats=((45, 56), (5, 20)))
        result = rebalance(weapon, 'raid', {('epic', ONE_HAND): linear_curve()}, self.weights)
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual(result.stats[0], (45, 56))
        self.assertGreater(result.stats[1][1], 50)
        self.assertIn('caster_weapon_spell_power', result.flags)

    def test_one_hand_and_off_hand_spell_power_counts_in_the_budget(self):
        curves = {('epic', ONE_HAND): linear_curve()}
        stats = ((45, 43), (5, 24))
        for inventory_type in (13, 22):
            weapon = item(item_class=2, inventory_type=inventory_type, stats=stats)
            result = rebalance(weapon, 'raid', curves, self.weights)
            self.assertEqual(result.status, 'unchanged')
            self.assertAlmostEqual(result.before, spend(stats, self.weights), places=1)
            self.assertNotIn('caster_weapon_spell_power', result.flags)
        main_hand = rebalance(item(item_class=2, inventory_type=21, stats=stats), 'raid', curves, self.weights)
        self.assertEqual(main_hand.status, 'rebalanced')

    def test_staff_spell_power_stays_outside_and_other_weapons_count_it(self):
        weights = self.weights
        staff = item(item_class=2, subclass=10, inventory_type=17, stats=((45, 100), (5, 20)))
        self.assertEqual(itemization.budgeted_stats(staff, weights), ((5, 20),))
        self.assertIn('caster_weapon_spell_power', itemization.flags_for(staff, weights))
        for subclass, inventory_type in ((5, 17), (6, 17), (19, 26), (2, 15), (16, 25)):
            weapon = item(item_class=2, subclass=subclass, inventory_type=inventory_type, stats=((45, 100), (5, 20)))
            self.assertEqual(itemization.budgeted_stats(weapon, weights), ((45, 100), (5, 20)))
            self.assertNotIn('caster_weapon_spell_power', itemization.flags_for(weapon, weights))


class ExpansionNameTests(unittest.TestCase):
    STOCK = (
        "INSERT INTO `item_template` VALUES\n"
        "(19019,2,7,-1,'Thunderfury, Blessed Blade of the Windseeker',30606,5,0,0,1,0,0,13,-1,-1,80,60,0),\n"
        "(31543,2,10,-1,'Adjudicator\\'s Staff',1,3,0,0,1,0,0,17,-1,-1,108,68,0),\n"
        "(23484,4,4,-1,'Fel Iron Plate Belt',1,2,0,0,1,0,0,6,-1,-1,90,61,0),\n"
        "(23577,2,4,-1,'The Hungering Cold',1,4,0,0,1,0,0,13,-1,-1,89,60,0),\n"
        "(12345,4,1,-1,'Shared Name',1,2,0,0,1,0,0,1,-1,-1,40,35,0),\n"
        "(40001,4,1,-1,'Shared Name',1,2,0,0,1,0,0,1,-1,-1,200,80,0);\n")

    def test_stock_rows_and_expansion_names(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'item_template.sql'
        path.write_text(self.STOCK, encoding='utf-8')
        rows = list(itemization.stock_items(path))
        self.assertEqual(rows[1], (31543, "Adjudicator's Staff", 108, 68))
        self.assertEqual(rows[0][1], 'Thunderfury, Blessed Blade of the Windseeker')
        self.assertEqual(itemization.expansion_names(rows), ["Adjudicator's Staff", 'Fel Iron Plate Belt'])

    def test_expansion_names_leave_the_scope(self):
        weights = Weights.load()
        weights.excluded_names = frozenset({"Adjudicator's Staff"})
        self.assertFalse(weights.in_scope(item(name="Adjudicator's Staff", required_level=60, item_level=108)))
        self.assertTrue(weights.in_scope(item(name='Lightborne Faceguard', required_level=60)))
        self.assertTrue(weights.in_scope(item(name="Adjudicator's Staff", required_level=55, item_level=55)))

    def test_worldforged_gear_from_level_55_uses_the_dungeon_window_outside_calibration(self):
        weights = Weights.load()
        weights.excluded_names = frozenset({"Adjudicator's Staff"})
        forged = item(name="Adjudicator's Staff", required_level=60, item_level=108, description='@Worldforged@')
        self.assertTrue(weights.in_scope(forged))
        self.assertFalse(weights.in_scope(item(required_level=54, description='@Worldforged@')))
        raid_source = [(409, 0, 'creature')]
        self.assertEqual(itemization.rule_for(forged, raid_source, {409: 2}, weights), 'dungeon')
        self.assertEqual(itemization.rule_for(item(), raid_source, {409: 2}, weights), 'raid')
        self.assertFalse(weights.calibrates(forged))
        self.assertFalse(weights.calibrates(item(description='@|cFFCC0000Bloodforged|r@')))
        self.assertTrue(weights.calibrates(item()))
        result = rebalance(item(stats=((4, 30), (7, 20)), description='@Worldforged@'), 'dungeon',
                           {('epic', CHEST): linear_curve()}, weights)
        self.assertEqual(result.status, 'rebalanced')


def write_spell_effects(path, spells):
    records = []
    for spell, effects in spells.items():
        record = bytearray(936)
        struct.pack_into('<I', record, 0, spell)
        for index, (effect, aura, trigger) in enumerate(effects):
            struct.pack_into('<I', record, (71 + index) * 4, effect)
            struct.pack_into('<I', record, (95 + index) * 4, aura)
            struct.pack_into('<I', record, (116 + index) * 4, trigger)
        records.append(bytes(record))
    path.write_bytes(struct.pack('<4s4I', b'WDBC', len(records), 234, 936, 1) + b''.join(records) + bytes(1))


class DamageProcTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'Spell.dbc'
        write_spell_effects(path, {
            100: [(2, 0, 0)],
            101: [(64, 0, 100)],
            102: [(6, 42, 100)],
            103: [(6, 42, 104)],
            104: [(6, 29, 0)],
            105: [(10, 0, 0)],
            106: [(6, 43, 0)],
            107: [(19, 0, 0)],
            108: [(64, 0, 108)],
        })
        self.spells = itemization.SpellEffects(path)
        self.weights = Weights.load()
        self.curves = {('epic', CHEST): linear_curve()}

    def test_damage_procs_follow_triggered_spells(self):
        source_item = item(proc_spells=(100, 101, 105, 107, 108), equip_spells=(102, 103, 106, 101638))
        self.assertEqual(itemization.damage_procs(source_item, self.spells), (100, 101, 107, 102, 106))
        self.assertEqual(itemization.damage_procs(item(proc_spells=(999,)), self.spells), ())
        self.assertEqual(itemization.damage_procs(source_item, self.spells, 'given'), ())
        self.assertEqual(itemization.damage_procs(source_item, self.spells, 'profession'), ())

    def test_proc_share_splits_the_budget_evenly_with_each_stat(self):
        shares = [self.weights.proc_share((100,), count) for count in (1, 2, 3, 4)]
        self.assertEqual([round(share, 4) for share in shares], [0.5, 0.3333, 0.25, 0.2])

    def test_damage_proc_takes_its_share_of_the_budget(self):
        source_item = item(stats=((4, 31),))
        plain = rebalance(source_item, 'dungeon', self.curves, self.weights)
        with_proc = rebalance(source_item, 'dungeon', self.curves, self.weights, damage_procs=(100,))
        self.assertEqual(plain.status, 'rebalanced')
        self.assertEqual(with_proc.status, 'unchanged')
        self.assertEqual(with_proc.proc_share, 0.5)
        self.assertIn('damage_proc', with_proc.flags)
        self.assertAlmostEqual(with_proc.before, 31 / 0.5, places=1)

    def test_rebalanced_proc_items_fill_the_rest_of_the_budget(self):
        source_item = item(stats=((4, 30), (7, 20), (32, 10)))
        result = rebalance(source_item, 'dungeon', self.curves, self.weights, damage_procs=(100,))
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual(result.proc_share, 0.25)
        stats_level = spend(result.stats, self.weights) / 0.75
        self.assertAlmostEqual(result.after, stats_level, places=1)
        low, high = self.weights.window('dungeon', 61)
        self.assertTrue(61 + low <= result.after <= 61 + high)

    def test_proc_share_overrides_and_proc_only_items(self):
        self.weights.damage_proc_overrides = {100: 0.3}
        self.assertEqual(self.weights.proc_share((102, 100), 4), 0.3)
        self.assertEqual(self.weights.proc_share((102, 100), 1), 0.5)
        self.assertEqual(self.weights.proc_share((102,), 4), 0.2)
        self.assertEqual(self.weights.proc_share((), 2), 0.0)
        proc_only = rebalance(item(stats=()), 'dungeon', self.curves, self.weights, damage_procs=(100,))
        self.assertEqual(proc_only.status, 'skipped:no_stats')
        self.assertEqual(proc_only.damage_procs, (100,))

    def test_proc_sheet(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with_stats = item(entry=1, name='Blade', proc_spells=(100,))
        single = item(entry=3, name='Wand', stats=((5, 20),), proc_spells=(100,))
        proc_only = item(entry=2, name='Charm', stats=(), proc_spells=(100,), item_level=58)
        rows = [(source_item, 'dungeon',
                 rebalance(source_item, 'dungeon', self.curves, self.weights, damage_procs=(100,)), None, None, 1.0)
                for source_item in (with_stats, single, proc_only)]
        path = Path(directory.name) / 'procs.csv'
        self.assertEqual(itemization.write_procs(path, self.weights, rows, path.with_name('missing.dbc')), 1)
        with path.open(encoding='utf-8-sig', newline='') as handle:
            written = list(csv.DictReader(handle, delimiter=';'))
        self.assertEqual([(row['spell'], row['proc_share'], row['items'], row['with_stats'], row['proc_only'],
                           row['item_levels'], row['item_names']) for row in written],
                         [('100', '0.33-0.50', '3', '2', '1', '58-61', 'Blade, Charm, Wand')])
        self.weights.damage_proc_overrides = {100: 0.4}
        itemization.write_procs(path, self.weights, rows, path.with_name('missing.dbc'))
        with path.open(encoding='utf-8-sig', newline='') as handle:
            self.assertEqual(next(csv.DictReader(handle, delimiter=';'))['proc_share'], '0.40')


def write_spell_records(path, spells):
    records = []
    strings = bytearray(1)
    for spell, entry in spells.items():
        record = bytearray(936)
        struct.pack_into('<I', record, 0, spell)
        if 'text' in entry:
            struct.pack_into('<I', record, 680, len(strings))
            strings += entry['text'].encode('utf-8') + b'\0'
        struct.pack_into('<I', record, 35 * 4, entry.get('chance', 0))
        struct.pack_into('<I', record, 40 * 4, entry.get('duration', 0))
        struct.pack_into('<I', record, 29 * 4, entry.get('recovery', 0))
        struct.pack_into('<I', record, 49 * 4, entry.get('stacks', 0))
        struct.pack_into('<I', record, 107 * 4, entry.get('creates', 0))
        for index, (effect, aura, trigger, points, misc, *target) in enumerate(entry['effects']):
            struct.pack_into('<I', record, (71 + index) * 4, effect)
            struct.pack_into('<I', record, (86 + index) * 4, target[0] if target else 1)
            struct.pack_into('<i', record, (74 + index) * 4, 1)
            struct.pack_into('<i', record, (80 + index) * 4, points - 1)
            struct.pack_into('<I', record, (95 + index) * 4, aura)
            struct.pack_into('<i', record, (110 + index) * 4, misc)
            struct.pack_into('<I', record, (116 + index) * 4, trigger)
            struct.pack_into('<I', record, (98 + index) * 4, entry.get('amplitudes', (0, 0, 0))[index])
        records.append(bytes(record))
    path.write_bytes(struct.pack('<4s4I', b'WDBC', len(records), 234, 936, len(strings)) + b''.join(records)
                     + bytes(strings))


class OnUseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        write_spell_records(self.root / 'Spell.dbc', {
            300: {'duration': 7, 'effects': [(6, 189, 0, 200, 1 << 2)]},
            301: {'duration': 7, 'effects': [(6, 22, 0, 100, 126)]},
            302: {'effects': [(2, 0, 0, 201, 0, 6)]},
            303: {'duration': 9, 'amplitudes': (1000, 0, 0), 'effects': [(6, 23, 304, 0, 0)]},
            304: {'effects': [(2, 0, 0, 28, 0, 18), (2, 0, 0, 28, 0, 1)]},
            305: {'duration': 7, 'recovery': 120000, 'effects': [(6, 189, 0, 200, 1 << 2)]},
            306: {'duration': 7, 'effects': [(6, 69, 0, 550, 1), (6, 69, 0, 15, 0)]},
            307: {'duration': 7, 'effects': [(6, 22, 0, -500, 1, 6), (6, 99, 0, -100, 0, 6), (6, 22, 0, 50, 1, 6)]},
            308: {'duration': 7, 'effects': [(6, 250, 0, 1500, 0)]},
            309: {'duration': 7, 'effects': [(6, 344, 0, 120, 0)]},
            310: {'duration': 7, 'effects': [(6, 102, 0, 60, 32), (6, 131, 0, 39, 32)]},
            312: {'effects': [(142, 0, 313, 120, 0)]},
            313: {'duration': 7, 'effects': [(6, 344, 0, 1, 0)]},
            314: {'text': 'Slightly increases your Stealth detection.', 'effects': [(6, 4, 0, 0, 0)]},
            311: {'duration': 7, 'text': 'Restores 3% health while out of combat.',
                  'effects': [(6, 189, 0, 200, 1 << 2)]},
        })
        write_dbc(self.root / 'SpellDuration.dbc', [(7, 15000, 0, 15000), (9, 10000, 0, 10000)], 4)
        self.spells = itemization.SpellEffects(self.root / 'Spell.dbc')
        self.durations = itemization.load_durations(self.root / 'SpellDuration.dbc')
        self.weights = Weights.load()
        self.weights.on_use_costs = {}

    def cost(self, source, cooldowns, ranks=None):
        return itemization.on_use_cost(source, self.spells, self.durations, cooldowns, ranks or {}, self.weights)

    def test_stat_buff_costs_effect_times_weight_times_duration_over_cooldown(self):
        source = item(entry=7, use_spells=(300,))
        points, source_name = self.cost(source, {(7, 300): (300000, 20000)})
        self.assertAlmostEqual(points, 200 * 1.0 * 15 / (300 + 1.5))
        self.assertEqual(source_name, 'formula')

    def test_resistance_costs_one_point_per_resistance(self):
        points, _ = self.cost(item(entry=7, use_spells=(301,)), {(7, 301): (300000, 0)})
        self.assertAlmostEqual(points, 100 * 15 / (300 + 1.5))

    def test_damage_costs_damage_per_second_of_cooldown_times_the_rate(self):
        points, _ = self.cost(item(entry=7, use_spells=(302,)), {(7, 302): (90000, 10000)})
        self.assertAlmostEqual(points, 201 / 90 * 0.3)

    def test_debuffs_cost_like_buffs_with_armor_at_its_debuff_weight(self):
        points, _ = self.cost(item(entry=7, use_spells=(307,)), {(7, 307): (120000, 0)})
        self.assertAlmostEqual(points, (500 * 0.14 + 100 * 0.5 * 0.2) * 15 / (120 + 1.5))

    def test_enemy_stat_debuffs_cost_a_fifth_of_the_same_stats_on_a_player(self):
        self.assertEqual(self.weights.enemy_stat_debuff_factor, 0.2)
        self.assertAlmostEqual(itemization.debuff_points(self.spells, 307, self.weights), 500 * 0.14 + 100 * 0.5 * 0.2)
        self.weights.enemy_stat_debuff_factor = 1.0
        self.assertAlmostEqual(itemization.debuff_points(self.spells, 307, self.weights), 500 * 0.14 + 100 * 0.5)

    def test_attack_power_against_a_creature_type_costs_its_own_weight(self):
        points, _ = self.cost(item(entry=7, use_spells=(310,)), {(7, 310): (60000, 0)})
        self.assertAlmostEqual(points, 60 * 0.4 * 15 / (60 + 1.5))

    def test_a_trigger_with_value_scales_the_triggered_buff_to_that_value(self):
        points, _ = self.cost(item(entry=7, use_spells=(312,)), {(7, 312): (120000, 0)})
        self.assertAlmostEqual(points, 120 * 0.5 * 15 / (120 + 1.5))

    def test_a_mythic_level_cost_follows_the_keystone_level(self):
        self.weights.on_use_costs = {'Ankh': {'per_mythic_level': 1.0}}
        keystone = item(name='Ankh', use_spells=(300,), description='@Mythic 12@')
        heroic = item(name='Ankh', use_spells=(300,), description='@Heroic Dungeon@')
        self.assertEqual(self.cost(keystone, {}), (12.0, 'given'))
        self.assertEqual(self.cost(heroic, {}), (0.0, 'given'))

    def test_bloodforged_copies_drop_resilience_unless_their_normal_has_it(self):
        self.weights.pvp_copy_drop_own = True
        normal = item(entry=10, name='Helm', stats=((4, 30),), slots=(1,), required_level=60)
        forged = item(entry=6000010, name='Bloodforged Helm', stats=((4, 25), (35, 14)), slots=(1, 10))
        pvp_normal = item(entry=11, name='Cowl', stats=((4, 30), (35, 22)), slots=(1, 2), required_level=60)
        pvp_forged = item(entry=6000011, name='Bloodforged Cowl', stats=((4, 25), (35, 17)), slots=(1, 2))
        only = item(entry=6000012, name='Bloodforged Ring', stats=((35, 9),), slots=(10,))
        _, dropped, _, kept, emptied = itemization.retype_items([normal, forged, pvp_normal, pvp_forged, only],
                                                              self.weights)
        self.assertEqual((dropped.stats, dropped.retyped), (((4, 25),), ((10, 0),)))
        self.assertEqual((kept.stats, kept.retyped), (((4, 25), (35, 17)), ()))
        self.assertEqual((emptied.stats, emptied.retyped), ((), ((10, 0),)))
        result = rebalance(emptied, 'dungeon', {('epic', CHEST): linear_curve()}, self.weights)
        itemization.mark_retyped([(emptied, 'dungeon', result, None, None, 1.0)])
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual(itemization.update_statement(emptied, result.stats).split(', ')[0],
                         'UPDATE `item_template` SET `stat_type10` = 0')

    def test_higher_ranks_follow_the_base_rank_stat_ratio(self):
        base = item(entry=1, name='Ring', item_level=60, stats=((4, 20), (7, 10)))
        heroic = item(entry=2, name='Ring', item_level=64, stats=((4, 12), (7, 24)), description='@Heroic Dungeon@')
        other_types = item(entry=3, name='Ring', item_level=68, stats=((5, 30),))
        kept, followed, own = itemization.follow_base_ratios([base, heroic, other_types], self.weights)
        self.assertIs(kept, base)
        self.assertIs(own, other_types)
        self.assertEqual(followed.ratio_from, 1)
        self.assertEqual(followed.export_stats, heroic.stats)
        values = dict(followed.stats)
        self.assertAlmostEqual(values[4] / values[7], 2.0, delta=0.1)
        self.assertAlmostEqual(itemization.cost(followed.stats, self.weights),
                               itemization.cost(heroic.stats, self.weights), delta=1.5)
        result = itemization.Result('unchanged', followed.stats)
        itemization.mark_retyped([(followed, 'dungeon', result, None, None, 1.0)])
        self.assertEqual(result.status, 'rebalanced')

    def test_a_stub_lowest_rank_is_not_the_base_and_follows_the_first_real_rank(self):
        stub = item(entry=1, name='Mask', item_level=60, stats=((7, 2), (3, 2), (32, 2), (35, 32)))
        real = item(entry=2, name='Mask', item_level=64, stats=((7, 31), (3, 27), (32, 14), (35, 32)))
        higher = item(entry=3, name='Mask', item_level=70, stats=((7, 20), (3, 20), (32, 20), (35, 32)))
        followed_stub, kept, followed = itemization.follow_base_ratios([stub, real, higher], self.weights)
        self.assertIs(kept, real)
        self.assertEqual((followed_stub.ratio_from, followed.ratio_from), (2, 2))
        values = dict(followed.stats)
        self.assertAlmostEqual(values[7] / values[32], 31 / 14, delta=0.2)
        self.assertGreater(dict(followed_stub.stats)[7], dict(followed_stub.stats)[32])

    def test_a_stub_without_a_real_rank_copies_its_replica_and_keeps_its_resilience(self):
        stub = item(entry=1, name='Helm', item_level=71, required_level=60,
                    stats=((7, 2), (3, 2), (32, 1), (6, 1), (35, 32)))
        replica = item(entry=2, name='Replica Helm', item_level=71, required_level=60,
                       stats=((7, 23), (32, 14), (3, 18)))
        followed, kept = itemization.follow_base_ratios([stub, replica], self.weights)
        self.assertIs(kept, replica)
        self.assertEqual(followed.stats, ((7, 23), (3, 18), (32, 14), (6, 1), (35, 32)))
        self.assertEqual(followed.ratio_from, 2)

    def test_caster_spell_power_follows_the_item_level_table(self):
        self.weights.caster_spell_power_tables = {'main_hand': {61: 40, 64: 44}, 'staff': {61: 56}}
        self.weights.caster_spell_power_bonus = {'Runesword': 0.15}
        weapon = dict(item_class=2, inventory_type=21, subclass=4)
        low = item(entry=1, name='Rod', item_level=57, stats=((5, 10), (45, 30)), **weapon)
        rod = item(entry=2, name='Rod', item_level=61, stats=((5, 10), (45, 36)), **weapon)
        rare = item(entry=3, name='Mace', item_level=64, quality=3, stats=((45, 30),), **weapon)
        sword = item(entry=4, name='Runesword', item_level=64, stats=((45, 36),), **weapon)
        sword_low = item(entry=6, name='Runesword', item_level=61, stats=((45, 30),), **weapon)
        staff = item(entry=5, name='Staff', item_level=61, item_class=2, inventory_type=17, subclass=10,
                     stats=((5, 10), (45, 49)))
        same_low, normal, quality, named, stick, named_low = itemization.normalize_caster_spell_power(
            [low, rod, rare, sword, staff, sword_low], self.weights)
        self.assertIs(same_low, low)
        self.assertEqual(normal.stats, ((5, 10), (45, 40)))
        self.assertEqual(normal.export_stats, rod.stats)
        self.assertEqual(dict(quality.stats)[45], round(44 * 0.885))
        self.assertEqual(dict(named.stats)[45], round(44 * 1.15))
        self.assertEqual(dict(named_low.stats)[45], 46)
        self.assertEqual(dict(stick.stats)[45], 56)

    def test_retyped_items_change_their_stat_types_and_write_them(self):
        self.weights.stat_retypes = {'Charge': ({32: 7, 36: 0}, frozenset((6, 7)))}
        source = item(entry=9, name='Charge', stats=((6, 22), (32, 14), (36, 12), (45, 45)), slots=(1, 2, 3, 4))
        changed, = itemization.retype_items([source], self.weights)
        self.assertEqual(changed.stats, ((6, 22), (7, 22), (45, 45)))
        self.assertEqual(changed.slots, (1, 2, 4))
        statement = itemization.update_statement(changed, changed.stats)
        self.assertTrue(statement.startswith('UPDATE `item_template` SET `stat_type2` = 7, `stat_type3` = 0, '
                                             '`stat_value1` = 22, `stat_value2` = 22, `stat_value3` = 0, '
                                             '`stat_value4` = 45, '))
        result = rebalance(changed, 'dungeon', {('epic', CHEST): linear_curve()}, self.weights)
        result.status = 'unchanged'
        itemization.mark_retyped([(changed, 'dungeon', result, None, None, 1.0)])
        self.assertEqual(result.status, 'rebalanced')

    def test_out_of_combat_or_seated_uses_cost_nothing(self):
        self.assertEqual(self.cost(item(entry=7, use_spells=(311,)), {(7, 311): (120000, 0)}), (0.0, 'free'))

    def test_effects_named_in_effect_text_costs_take_their_points(self):
        self.weights.effect_text_costs = (('stealth detection', 9.0, frozenset((12,))),)
        trinket = item(inventory_type=12, equip_spells=(314,))
        ring = item(inventory_type=11, equip_spells=(314,))
        self.assertEqual(itemization.effect_text_points(trinket, self.spells, self.weights), 9.0)
        self.weights.stat_count_skip_use_slots = frozenset((12,))
        on_use_trinket = item(inventory_type=12, stats=((4, 10),), use_spells=(300,))
        on_use_ring = item(inventory_type=11, stats=((4, 10),), use_spells=(300,))
        self.assertEqual((itemization.stat_count(on_use_trinket, self.spells, self.weights),
                          itemization.stat_count(on_use_ring, self.spells, self.weights)), (1, 2))
        stats_only = item(inventory_type=12, stats=((4, 10),), equip_spells=(314,), use_spells=(311,))
        self.assertEqual(itemization.stat_count(stats_only, self.spells, self.weights), 1)
        self.assertEqual(itemization.effect_text_points(ring, self.spells, self.weights), 0)

    def test_on_use_and_proc_fields_count_as_stats(self):
        source = item(stats=((4, 10), (7, 5)), use_spells=(300,), proc_spells=(302,))
        self.assertEqual(itemization.stat_count(source, self.spells, self.weights), 4)
        caster = item(item_class=2, inventory_type=21, subclass=4, stats=((5, 10), (36, 8), (45, 40)))
        self.assertEqual(itemization.stat_count(caster, self.spells, self.weights), 3)
        self.weights.stat_count_budget = {1: 0.73, 3: 0.96, 4: 1.0, 8: 1.045}
        self.assertEqual(itemization.stat_count_factor(item(stats=((4, 10),)), self.spells, self.weights),
                         (0.73, 1))
        self.weights.stat_count_exempt = frozenset(('Gem',))
        self.assertEqual(itemization.stat_count_factor(item(name='Gem', stats=((7, 1),)), self.spells, self.weights),
                         (1.0, 1))
        many = item(stats=tuple((stat, 5) for stat in (3, 4, 5, 6, 7, 31, 32, 36, 37)))
        self.assertEqual(itemization.stat_count_factor(many, self.spells, self.weights), (1.045, 9))

    def test_trinket_attack_power_costs_more_but_its_procs_keep_the_general_weight(self):
        weights = Weights.load()
        trinket = item(inventory_type=12)
        self.assertEqual(weights.for_item(trinket).stats[38], 0.65)
        self.assertEqual(weights.for_item(trinket).stats[45], 0.88)
        priced = itemization.general_priced(((38, 100.0), (7, 30.0)), trinket, weights, weights.for_item(trinket))
        self.assertAlmostEqual(dict(priced)[38] * 0.65, 100 * 0.5)
        self.assertEqual(dict(priced)[7], 30.0)

    def test_the_stat_count_factor_scales_the_budget(self):
        curves = {('epic', CHEST): linear_curve()}
        full = rebalance(item(stats=((4, 40),)), 'dungeon', curves, self.weights)
        reduced = rebalance(item(stats=((4, 40),)), 'dungeon', curves, self.weights, budget_factor=0.73)
        self.assertAlmostEqual(dict(reduced.stats)[4] / dict(full.stats)[4], 0.73, delta=0.03)

    def test_max_health_costs_health_per_second_of_cooldown_without_duration(self):
        points, _ = self.cost(item(entry=7, use_spells=(308,)), {(7, 308): (180000, 0)})
        self.assertAlmostEqual(points, 1500 * 0.09 / 180)

    def test_ascension_attack_power_aura_counts_as_attack_power(self):
        points, _ = self.cost(item(entry=7, use_spells=(309,)), {(7, 309): (120000, 0)})
        self.assertAlmostEqual(points, 120 * 0.5 * 15 / (120 + 1.5))

    def test_bloodforged_copies_of_profession_items_are_free_and_given_costs_still_win(self):
        normal = item(entry=7, name='Figurine', use_spells=(300,))
        forged = item(entry=6000007, name='Bloodforged Figurine', use_spells=(300,))
        free = itemization.profession_entries({7}, [normal, forged, item(entry=8, name='Other')], self.weights)
        self.assertEqual(free, frozenset((7, 6000007)))
        self.weights.on_use_costs = {'Figurine': 1}
        self.assertEqual(itemization.on_use_cost(forged, self.spells, self.durations, {}, {}, self.weights, free),
                         (1.0, 'given'))

    def test_profession_items_cost_nothing_for_their_effects(self):
        source = item(entry=7, use_spells=(300,))
        self.assertEqual(itemization.on_use_cost(source, self.spells, self.durations, {(7, 300): (300000, 0)}, {},
                                                 self.weights, frozenset((7,))), (0.0, 'profession'))
        path = self.root / 'professions'
        path.write_text('entry,name,ItemLevel,RequiredSkill,RequiredSkillRank\n'
                        '7,Figurine - Scorpid, Dark,60,755,300\n', encoding='utf-8')
        self.assertEqual(itemization.read_profession_items(path), frozenset((7,)))

    def test_absorb_costs_absorb_per_second_of_cooldown_times_the_rate(self):
        points, _ = self.cost(item(entry=7, use_spells=(306,)), {(7, 306): (180000, 0)})
        self.assertAlmostEqual(points, 550 / 180 * 0.7)

    def test_periodic_damage_counts_every_tick_but_not_damage_to_yourself(self):
        self.assertEqual(itemization.use_damage(self.spells, self.durations, 303), 280.0)

    def test_cooldown_falls_back_to_the_spell_then_a_long_category_cooldown(self):
        source = item(entry=7, use_spells=(305,))
        self.assertEqual(itemization.use_cooldown(source, 305, self.spells, {}, self.weights), 120.0)
        plain = item(entry=8, use_spells=(300,))
        self.assertEqual(itemization.use_cooldown(plain, 300, self.spells, {(8, 300): (-1, 20000)}, self.weights), 0.0)
        self.assertEqual(itemization.use_cooldown(plain, 300, self.spells, {(8, 300): (-1, 1800000)}, self.weights),
                         1800.0)
        self.assertEqual(self.cost(plain, {(8, 300): (-1, 20000)}), (0.0, ''))

    def test_copies_take_the_cooldown_of_a_same_name_item(self):
        lowest = item(entry=7, name='Charm', use_spells=(300,))
        forged = item(entry=6000007, name='Bloodforged Charm', use_spells=(300,))
        lookup = itemization.cooldown_lookup({(7, 300): (300000, 0)}, [lowest, forged], self.weights)
        self.assertEqual(itemization.use_cooldown(forged, 300, self.spells, lookup, self.weights), 300.0)

    def test_given_costs_win_and_follow_the_item_level_ranks(self):
        self.weights.on_use_costs = {'Cloak': [3, 3, 4], 'Hat': 0.5}
        cloaks = [item(entry=10 + index, name='Cloak', item_level=level, use_spells=(300,))
                  for index, level in enumerate((70, 60, 64))]
        ranks = itemization.on_use_ranks(cloaks, self.weights)
        self.assertEqual([self.cost(cloak, {}, ranks) for cloak in cloaks],
                         [(4.0, 'given'), (3.0, 'given'), (3.0, 'given')])
        self.assertEqual(self.cost(item(name='Hat', use_spells=(300,)), {}), (0.5, 'given'))
        with self.assertRaises(SystemExit):
            itemization.on_use_ranks(cloaks[:2], self.weights)

    def test_on_use_overrides_are_not_priced_twice(self):
        self.weights.on_use_overrides = {300: ((45, 32.1),)}
        self.assertEqual(self.cost(item(entry=7, use_spells=(300,)), {(7, 300): (300000, 0)}), (0.0, ''))

    def test_item_cooldowns_read_names_with_commas(self):
        path = self.root / 'cooldowns'
        header = ['entry', 'name'] + ['%s_%d' % (column, slot) for slot in range(1, 6) for column in (
            'spellid', 'spelltrigger', 'spellcooldown', 'spellcategory', 'spellcategorycooldown')]
        empty = ['0', '0', '-1', '0', '-1'] * 3
        rows = ['22589,Atiesh, Greatstaff of the Guardian,28142,1,-1,0,-1,31796,0,120000,1141,20000,' + ','.join(empty),
                '43667,Book of Clever Tricks,59202,0,300000,0,0,' + ','.join(['0', '0', '-1', '0', '-1'] * 4)]
        path.write_text('\n'.join([','.join(header)] + rows) + '\n', encoding='utf-8')
        self.assertEqual(itemization.read_item_cooldowns(path), {(22589, 31796): (120000, 20000),
                                                                (43667, 59202): (300000, 0)})

    def test_a_proc_debuff_that_fills_the_budget_keeps_the_stat_floor(self):
        debuff = itemization.StatProc(1, 2, 1.0, 0.0, 60.0, ((self.weights.proc_debuff_stat, 70.0),), 1.0, 1.0,
                                      False)
        result = rebalance(item(stats=((4, 40), (7, 30))), 'dungeon', {('epic', CHEST): linear_curve()},
                           self.weights, stat_procs=(debuff,))
        self.assertIn('proc_floor', result.flags)
        low, high = (share * 61 for share in self.weights.proc_floor_shares)
        self.assertTrue(low <= itemization.cost(result.stats, self.weights) <= high)

    def test_an_on_use_cost_that_fills_the_budget_keeps_the_stat_floor(self):
        result = rebalance(item(stats=((4, 40), (7, 30))), 'dungeon', {('epic', CHEST): linear_curve()},
                           self.weights, fixed=((self.weights.on_use_stat, 70.0),))
        self.assertEqual(result.status, 'rebalanced')
        self.assertIn('proc_floor', result.flags)
        low, high = (share * 61 for share in self.weights.proc_floor_shares)
        self.assertTrue(low <= itemization.cost(result.stats, self.weights) <= high)

    def test_an_on_use_cost_that_leaves_little_room_squeezes_the_stats(self):
        source = item(stats=((4, 40), (7, 30)))
        curve = linear_curve()
        squeeze = itemization.effects_squeeze_stats
        self.assertTrue(squeeze(source, 'dungeon', curve, self.weights, 0.0, ((self.weights.on_use_stat, 40.0),)))
        self.assertFalse(squeeze(source, 'dungeon', curve, self.weights, 0.0, ((self.weights.on_use_stat, 10.0),)))

    def test_on_use_cost_counts_inside_the_budget_as_a_linear_fixed_stat(self):
        fixed = ((self.weights.on_use_stat, 10.0),)
        self.assertAlmostEqual(itemization.cost((), self.weights, fixed), 10.0)
        result = rebalance(item(stats=((4, 40),)), 'dungeon', {('epic', CHEST): linear_curve()}, self.weights,
                           fixed=fixed)
        self.assertEqual(result.stats, ((4, 51),))


class StatProcTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        write_spell_records(self.root / 'Spell.dbc', {
            200: {'chance': 10, 'effects': [(6, 42, 201, 0, 0)]},
            201: {'duration': 7, 'effects': [(6, 29, 0, 100, 0)]},
            202: {'duration': 7, 'effects': [(6, 189, 0, 50, 0b111 << 17), (6, 99, 0, 40, 0),
                                             (6, 124, 0, 40, 0)]},
            203: {'duration': 7, 'effects': [(6, 13, 0, 60, 126), (6, 135, 0, 60, 0), (6, 29, 0, 10, -1)]},
            204: {'duration': 7, 'effects': [(6, 189, 0, 20, 1 << 19), (6, 34, 0, 300, 0), (6, 35, 0, 200, 0)]},
            205: {'chance': 100, 'effects': [(6, 42, 202, 0, 0)]},
            206: {'chance': 101, 'duration': 7, 'recovery': 20000, 'effects': [(6, 29, 0, 50, 0)]},
            207: {'duration': 7, 'effects': [(6, 99, 0, 100, 0, 6), (6, 29, 0, 30, 1, 1)]},
            208: {'duration': 7, 'effects': [(6, 189, 0, 280, 0b11 << 8), (6, 99, 0, 220, 0), (6, 124, 0, 260, 0)]},
            209: {'duration': 7, 'effects': [(6, 85, 0, 30, 0, 21), (6, 85, 0, 12, 0, 1)]},
            210: {'duration': 7, 'effects': [(6, 189, 0, 120, 0b111 << 8), (6, 189, 0, -240, 0b111 << 5)]},
            211: {'duration': 8, 'effects': [(6, 189, 0, 500, 1 << 18)]},
            212: {'duration': 7, 'effects': [(6, 13, 0, 25, 126)]},
            213: {'chance': 10, 'effects': [(6, 42, 210, 0, 0)]},
            214: {'chance': 100, 'text': 'Taking damage when below 35% health grants Parry.',
                  'effects': [(6, 42, 201, 0, 0)]},
            215: {'chance': 100, 'text': 'Melee attacks which reduce you below $s1% health grant Dodge.',
                  'effects': [(6, 42, 201, 20, 0)]},
            216: {'chance': 100, 'text': 'Parrying an attack has a chance to increase your Strength.',
                  'effects': [(6, 42, 201, 0, 0)]},
            217: {'chance': 100, 'text': 'Whenever your attack is dodged, parried or blocked, gain haste.',
                  'effects': [(6, 42, 201, 0, 0)]},
            218: {'duration': 7, 'effects': [(6, 189, 0, 40, 0b111 << 8, 21)]},
            219: {'duration': 7, 'effects': [(6, 345, 0, 80, 127)]},
            240: {'chance': 10, 'effects': [(6, 42, 241, 0, 0)]},
            241: {'duration': 7, 'effects': [(6, 22, 0, -200, 1, 6)]},
            220: {'effects': [(6, 23, 221, 0, 0)]},
            221: {'duration': 7, 'stacks': 10, 'effects': [(6, 29, 0, 4, 2)]},
            222: {'creates': 5, 'effects': [(24, 0, 0, 1, 0)]},
            223: {'effects': [(6, 29, 0, 12, 0)]},
            224: {'duration': 7, 'effects': [(6, 13, 0, 50, 4)]},
            225: {'effects': [(6, 23, 224, 0, 0)]},
            226: {'effects': [(6, 15, 0, 20, 0)]},
            250: {'chance': 5, 'effects': [(6, 42, 251, 0, 0)]},
            251: {'effects': [(30, 0, 0, 500, 0)]},
            252: {'chance': 10, 'effects': [(6, 42, 253, 0, 0)]},
            253: {'duration': 7, 'effects': [(6, 22, 0, 65, 4), (6, 22, 0, 100, 1)]},
            254: {'duration': 7, 'effects': [(6, 344, 0, 24, 0)]},
            255: {'chance': 100, 'effects': [(6, 42, 254, 0, 0)]},
            256: {'chance': 100, 'text': 'Taking damage when below 35% health grants resistance.',
                  'effects': [(6, 42, 253, 0, 0)]},
            257: {'chance': 100, 'text': 'Restores mana or rage; cannot occur more than once every 10 seconds.',
                  'effects': [(6, 42, 258, 0, 0)]},
            258: {'effects': [(30, 0, 0, 150, 0), (30, 0, 0, 200, 1)]},
        })
        write_dbc(self.root / 'SpellDuration.dbc', [(7, 15000, 0, 15000), (8, 3000, 0, 3000)], 4)
        self.spells = itemization.SpellEffects(self.root / 'Spell.dbc')
        self.durations = itemization.load_durations(self.root / 'SpellDuration.dbc')
        self.weights = Weights.load()
        self.curves = {('epic', CHEST): linear_curve()}

    def test_uptime_is_duration_over_cooldown_plus_attempts_per_proc(self):
        self.assertAlmostEqual(itemization.proc_uptime(0.05, 45.0, 15.0, self.weights), 15.0 / (45.0 + 1.5 / 0.05))
        self.assertEqual(itemization.proc_uptime(1.0, 0.0, 15.0, self.weights), 1.0)
        self.assertAlmostEqual(itemization.proc_uptime(0.02, 0.0, 15.0, self.weights), 15.0 / 75.0)
        self.assertIsNone(itemization.proc_uptime(0.0, 45.0, 15.0, self.weights))
        self.assertIsNone(itemization.proc_uptime(0.1, 45.0, 0.0, self.weights))

    def test_chance_on_hit_debuffs_cost_like_buffs(self):
        source = item(equip_spells=(240,))
        procs = itemization.stat_procs(source, self.spells, self.durations, {}, self.weights)
        self.assertEqual(len(procs), 1)
        self.assertEqual(procs[0].stats, ((self.weights.proc_debuff_stat, 200 * 0.14),))

    def test_stat_auras_map_to_item_stats(self):
        self.assertEqual(itemization.aura_stats(self.spells, 201), ((4, 100.0),))
        self.assertEqual(dict(itemization.aura_stats(self.spells, 202)), {36: 50.0, 38: 40.0})
        self.assertEqual(dict(itemization.aura_stats(self.spells, 203)),
                         {4: 10.0, 3: 10.0, 7: 10.0, 5: 10.0, 6: 10.0, 45: 60.0})
        self.assertEqual(dict(itemization.aura_stats(self.spells, 204)), {30: 20.0, 1: 300.0, 0: 200.0})

    def test_equip_proc_uses_its_chance_and_the_spell_proc_cooldown(self):
        source_item = item(equip_spells=(200,))
        plain = itemization.stat_procs(source_item, self.spells, self.durations, {}, self.weights)
        self.assertEqual([(proc.spell, proc.buff, proc.chance, proc.duration) for proc in plain],
                         [(200, 201, 0.1, 15.0)])
        self.assertAlmostEqual(plain[0].uptime, 1.0)
        cooled = itemization.stat_procs(source_item, self.spells, self.durations, {200: (0.0, 0.0, 45000)},
                                        self.weights)
        self.assertAlmostEqual(cooled[0].uptime, 0.25)
        self.assertEqual(itemization.proc_equivalents(cooled, self.weights), ((4, 25.0),))

    def test_chance_on_hit_ppm_uses_the_weapon_speed(self):
        weapon = item(item_class=2, inventory_type=13, proc_spells=(201,), proc_rates=(1.0,), delay=3000)
        procs = itemization.stat_procs(weapon, self.spells, self.durations, {}, self.weights)
        self.assertAlmostEqual(procs[0].chance, 0.05)
        self.assertAlmostEqual(procs[0].uptime, 15.0 / 30.0)
        armor = item(proc_spells=(201,), proc_rates=(2.0,))
        self.assertAlmostEqual(itemization.stat_procs(armor, self.spells, self.durations, {}, self.weights)[0].chance,
                               0.05)

    def test_chance_on_hit_without_ppm_uses_the_normalized_weapon_chance_and_spell_cooldown(self):
        weapon = item(item_class=2, inventory_type=13, proc_spells=(206,), delay=2500)
        proc = itemization.stat_procs(weapon, self.spells, self.durations, {206: (100.0, 0.0, 99000)},
                                      self.weights)[0]
        self.assertAlmostEqual(proc.chance, 2.5 * 1.8 / 100)
        self.assertEqual(proc.cooldown, 20.0)
        armor = item(proc_spells=(206,))
        self.assertAlmostEqual(itemization.stat_procs(armor, self.spells, self.durations, {}, self.weights)[0].chance,
                               1.5 * 1.8 / 100)

    def test_auras_on_enemies_are_not_stat_buffs(self):
        self.assertEqual(itemization.aura_stats(self.spells, 207), ((3, 30.0),))

    def test_melee_and_ranged_copies_of_one_stat_count_once(self):
        self.assertEqual(dict(itemization.aura_stats(self.spells, 208)), {32: 280.0, 38: 220.0})

    def test_mana_regeneration_granted_to_others_keeps_a_sixth_of_its_value(self):
        self.assertEqual(itemization.aura_stats(self.spells, 209, 1 / 6), ((43, 17.0),))

    def test_fixed_stats_from_bonus_armor_equip_auras_stacks_and_on_use_overrides(self):
        self.weights.on_use_overrides = {909500: ((45, 32.1),)}
        source_item = item(bonus_armor=140, equip_spells=(220, 223, 101638), use_spells=(909500,))
        self.assertEqual(dict(itemization.fixed_stats(source_item, self.spells, self.weights)),
                         {50: 140.0, 4: 12.0, 7: 40.0, 45: 32.1})
        self.assertEqual(itemization.fixed_stats(item(equip_spells=(200,)), self.spells, self.weights), ())

    def test_bonus_armor_costs_one_fourteenth_per_point(self):
        fixed = itemization.fixed_stats(item(bonus_armor=140), self.spells, self.weights)
        self.assertAlmostEqual(itemization.cost((), self.weights, fixed), 140 * 0.07143, places=4)
        result = rebalance(item(stats=((4, 40),)), 'dungeon', self.curves, self.weights, fixed=fixed)
        self.assertEqual(result.stats, ((4, 51),))
        self.assertAlmostEqual(result.after, 51 + 140 * 0.07143, places=1)
        self.assertEqual(result.fixed_stats, ((50, 140.0),))

    def test_spells_that_create_items(self):
        self.assertEqual(self.spells.created_items(), {5})

    def test_single_school_spell_power_and_worldforged_equip_effects(self):
        self.assertEqual(itemization.aura_stats(self.spells, 224, single_school_factor=0.7), ((45, 35.0),))
        self.assertEqual(itemization.aura_stats(self.spells, 212, single_school_factor=0.7), ((45, 25.0),))
        forged = item(equip_spells=(225,), description='@Worldforged@')
        self.assertEqual(itemization.fixed_stats(forged, self.spells, self.weights), ((45, 17.5),))
        self.assertEqual(itemization.fixed_stats(item(equip_spells=(225,)), self.spells, self.weights), ((45, 35.0),))

    def test_points_override_sets_the_whole_proc_value(self):
        self.weights.stat_proc_overrides = {200: {'points': 1.0}}
        procs = itemization.stat_procs(item(equip_spells=(200,)), self.spells, self.durations, {}, self.weights)
        self.assertAlmostEqual(dict(itemization.proc_equivalents(procs, self.weights))[4], 1.0)

    def test_damage_shields_take_half_the_even_share(self):
        self.assertEqual(itemization.damage_shields(item(equip_spells=(226, 200)), self.spells), (226,))
        self.assertAlmostEqual(self.weights.proc_share((), 3, (226,)), 0.125)
        self.assertAlmostEqual(self.weights.proc_share((100,), 3, (226,)), 0.25)

    def test_large_bonus_armor_keeps_half_the_budget_for_regular_stats(self):
        fixed = itemization.fixed_stats(item(bonus_armor=700), self.spells, self.weights)
        result = rebalance(item(stats=((4, 40), (7, 30))), 'dungeon', self.curves, self.weights, fixed=fixed)
        self.assertIn('proc_floor', result.flags)
        self.assertGreaterEqual(itemization.cost(result.stats, self.weights), 0.45 * 61)

    def test_proc_floor_ignores_cuts_the_proc_did_not_cause(self):
        heavy = item(stats=((4, 200), (7, 100)), equip_spells=(200,))
        procs = itemization.stat_procs(heavy, self.spells, self.durations, {200: (0.0, 0.0, 45000)}, self.weights)
        result = rebalance(heavy, 'dungeon', self.curves, self.weights, stat_procs=procs)
        self.assertNotIn('proc_floor', result.flags)

    def test_ascension_flat_spell_power_aura_is_spell_power(self):
        self.assertEqual(itemization.aura_stats(self.spells, 219), ((45, 80.0),))

    def test_other_buffs_that_cannot_reach_the_caster_keep_half_their_value(self):
        self.assertEqual(itemization.aura_stats(self.spells, 218, 1 / 6, 0.5), ((32, 20.0),))

    def test_health_threshold_and_avoidance_conditions(self):
        factors = [itemization.condition_factor(self.spells, spell, self.weights) for spell in (214, 215, 216, 217)]
        self.assertEqual([round(factor, 3) for factor in factors], [0.55, 0.55, 0.5, 1.0])
        procs = itemization.stat_procs(item(equip_spells=(214,)), self.spells, self.durations, {}, self.weights)
        self.assertAlmostEqual(dict(itemization.proc_equivalents(procs, self.weights))[4], 55.0)

    def test_negative_buff_stats_and_a_fixed_uptime_override(self):
        self.weights.stat_proc_overrides = {210: {'uptime': 0.25}}
        procs = itemization.stat_procs(item(equip_spells=(213,)), self.spells, self.durations, {}, self.weights)
        self.assertEqual(dict(itemization.proc_equivalents(procs, self.weights)), {32: 30.0, 31: -60.0})

    def test_short_single_haste_buffs_keep_two_thirds_then_ninety_percent(self):
        pistol = item(item_class=2, inventory_type=26, proc_spells=(211,), proc_rates=(0.5,), delay=2600)
        proc = itemization.stat_procs(pistol, self.spells, self.durations, {}, self.weights)[0]
        self.assertTrue(proc.short)
        uptime = 3.0 / (1.5 / (0.5 * 2.6 / 60))
        self.assertAlmostEqual(proc.uptime, uptime)
        self.assertAlmostEqual(dict(itemization.proc_equivalents((proc,), self.weights))[29],
                               500 * uptime * 0.66667 * 0.9, places=4)

    def test_melee_spell_power_procs_on_main_hand_weapons_stay_outside_the_budget(self):
        main_hand = item(item_class=2, inventory_type=21, proc_spells=(212,), delay=2000)
        one_hand = item(item_class=2, inventory_type=13, proc_spells=(212,), delay=2000)
        self.assertEqual(itemization.stat_procs(main_hand, self.spells, self.durations, {}, self.weights), ())
        self.assertEqual(len(itemization.stat_procs(one_hand, self.spells, self.durations, {}, self.weights)), 1)

    def test_factor_chance_factor_and_ppm_overrides(self):
        source_item = item(equip_spells=(200,))
        self.weights.stat_proc_overrides = {200: {'factor': 0.15}}
        procs = itemization.stat_procs(source_item, self.spells, self.durations, {}, self.weights)
        self.assertEqual(itemization.proc_equivalents(procs, self.weights), ((4, 15.0),))
        self.weights.stat_proc_overrides = {200: {'chance_factor': 0.05}}
        self.assertAlmostEqual(
            itemization.stat_procs(source_item, self.spells, self.durations, {}, self.weights)[0].chance, 0.005)
        self.weights.stat_proc_overrides = {200: {'ppm': 2.0}}
        self.assertAlmostEqual(
            itemization.stat_procs(source_item, self.spells, self.durations, {}, self.weights)[0].chance, 0.05)

    def test_proc_mana_restore_costs_value_times_weight_times_chance(self):
        points = itemization.proc_effect_points(item(equip_spells=(250,)), self.spells, self.durations, {},
                                                self.weights)
        self.assertAlmostEqual(points, 500 * self.weights.stats[0] * 0.05)

    def test_proc_resistance_costs_magic_resistance_times_chance_without_armor(self):
        points = itemization.proc_effect_points(item(equip_spells=(252,)), self.spells, self.durations, {},
                                                self.weights)
        self.assertAlmostEqual(points, 65 * self.weights.on_use_resistance_weight * 0.1)

    def test_proc_effect_keeps_the_health_threshold_factor(self):
        points = itemization.proc_effect_points(item(equip_spells=(256,)), self.spells, self.durations, {},
                                                self.weights)
        self.assertAlmostEqual(points, 65 * self.weights.on_use_resistance_weight
                               * self.weights.health_threshold_factor)

    def test_instant_restore_with_a_cooldown_costs_value_over_cooldown(self):
        points = itemization.proc_effect_points(item(equip_spells=(257,)), self.spells, self.durations, {},
                                                self.weights)
        self.assertAlmostEqual(points, (150 * self.weights.stats[0] + 20 * self.weights.rage_weight) / 10)

    def test_named_item_rage_override_replaces_the_data_rage(self):
        reaper = item(name='Spinal Reaper', equip_spells=(257,))
        self.weights.proc_rage_overrides = {'Spinal Reaper': 10.0}
        points = itemization.proc_effect_points(reaper, self.spells, self.durations, {}, self.weights)
        self.assertAlmostEqual(points, (150 * self.weights.stats[0] + 10 * self.weights.rage_weight) / 10)
        self.assertEqual(Weights.load().proc_rage_overrides, {'Spinal Reaper': 10.0})

    def test_proc_resistance_is_capped_by_its_cooldown_uptime(self):
        source = item(equip_spells=(256,))
        points = itemization.proc_effect_points(source, self.spells, self.durations, {256: (0.0, 0.0, 120000)},
                                                self.weights)
        uptime = 15.0 / (120.0 + 1.5)
        self.assertAlmostEqual(points, 65 * self.weights.on_use_resistance_weight * uptime
                               * self.weights.health_threshold_factor)
        moltenflow = itemization.proc_effect_points(item(equip_spells=(252,)), self.spells, self.durations,
                                                    {252: (0.0, 0.0, 30000)}, self.weights)
        self.assertAlmostEqual(moltenflow, 65 * self.weights.on_use_resistance_weight * 0.1)

    def test_tooltip_cooldowns(self):
        self.assertEqual(itemization.tooltip_cooldown('cannot occur more than once every 10 seconds.'), 10.0)
        self.assertEqual(itemization.tooltip_cooldown('This can only occur once every 2 minutes.'), 120.0)
        self.assertEqual(itemization.tooltip_cooldown('for 10 seconds. (30sec. internal cooldown)'), 30.0)
        self.assertEqual(itemization.tooltip_cooldown('Restores 500 mana.'), 0.0)

    def test_proc_effect_below_the_noise_floor_is_dropped(self):
        self.weights.stats = {**self.weights.stats, 0: 0.0001}
        points = itemization.proc_effect_points(item(equip_spells=(250,)), self.spells, self.durations, {},
                                                self.weights)
        self.assertEqual(points, 0.0)

    def test_ascension_attack_power_buff_is_priced_only_when_named(self):
        source = item(equip_spells=(255,))
        self.assertEqual(itemization.stat_procs(source, self.spells, self.durations, {}, self.weights), ())
        self.weights.stat_proc_overrides = {254: {'uptime': 0.1626, 'ascension_attack_power': 1.0}}
        procs = itemization.stat_procs(source, self.spells, self.durations, {}, self.weights)
        self.assertEqual([(proc.buff, proc.stats, proc.uptime) for proc in procs], [(254, ((38, 24.0),), 0.1626)])

    def test_named_item_effect_cost(self):
        weights = Weights.load()
        leggings = item(name='Emberweave Leggings')
        self.assertEqual(itemization.effect_text_points(leggings, self.spells, weights), 5.0)
        self.assertEqual(itemization.effect_text_points(item(), self.spells, weights), 0.0)

    def test_weights_file_overrides(self):
        weights = Weights.load()
        self.assertEqual(weights.stat_proc_overrides[316559], {'uptime': 0.0328})
        self.assertEqual(weights.stat_proc_overrides[312422], {'uptime': 0.1626, 'ascension_attack_power': 1.0})
        self.assertEqual(weights.stat_proc_overrides[317372], {'factor': 0.15})
        self.assertEqual(weights.stat_proc_overrides[304239], {'chance_factor': 0.05})
        self.assertEqual(weights.stat_proc_overrides[202095], {'ppm': 0.5})
        self.assertEqual((weights.short_buff_seconds, weights.single_haste_factor), (3.0, 0.9))
        self.assertAlmostEqual(weights.others_mana_factor, 1 / 6, places=4)

    def test_stat_proc_takes_its_value_from_the_budget(self):
        source_item = item(stats=((4, 40),), equip_spells=(200,))
        procs = itemization.stat_procs(source_item, self.spells, self.durations, {200: (0.0, 0.0, 45000)},
                                       self.weights)
        result = rebalance(source_item, 'dungeon', self.curves, self.weights, stat_procs=procs)
        self.assertIn('stat_proc', result.flags)
        self.assertEqual(result.proc_stats, ((4, 25.0),))
        self.assertAlmostEqual(result.before, 65.0, places=1)
        self.assertEqual(result.status, 'rebalanced')
        self.assertEqual(result.stats, ((4, 36),))
        self.assertAlmostEqual(result.after, 61.0, places=1)

    def test_stats_cut_below_half_by_a_proc_return_to_half_the_budget(self):
        source_item = item(stats=((4, 40),), equip_spells=(200,))
        procs = itemization.stat_procs(source_item, self.spells, self.durations, {200: (0.0, 0.0, 15000)},
                                       self.weights)
        self.assertEqual(itemization.proc_equivalents(procs, self.weights), ((4, 50.0),))
        result = rebalance(source_item, 'dungeon', self.curves, self.weights, stat_procs=procs)
        self.assertIn('proc_floor', result.flags)
        self.assertEqual(result.status, 'rebalanced')
        self.assertTrue(0.45 * 61 <= result.stats[0][1] <= 0.55 * 61)
        self.assertAlmostEqual(result.after, result.stats[0][1] + 50.0, places=1)

    def test_named_proc_items_lose_a_quarter_plus_five_percent_per_extra_stat(self):
        procs = itemization.stat_procs(item(equip_spells=(200,)), self.spells, self.durations, {}, self.weights)
        blade = item(name='The Untamed Blade', stats=((4, 32), (7, 16)), equip_spells=(200,))
        result = rebalance(blade, 'raid', self.curves, self.weights, stat_procs=procs)
        self.assertIn('proc_cut', result.flags)
        self.assertEqual(result.status, 'rebalanced')
        kept = itemization.cost(result.stats, self.weights) / itemization.cost(blade.stats, self.weights)
        self.assertAlmostEqual(kept, 0.70, delta=0.02)
        claw = item(name="Eskhandar's Right Claw", stats=((3, 4),), equip_spells=(200,))
        self.assertEqual(rebalance(claw, 'raid', self.curves, self.weights, stat_procs=procs).stats, ((3, 3),))
        felstriker = item(name='Felstriker', stats=((37, 2), (38, 14)), equip_spells=(200,))
        cut = rebalance(felstriker, 'raid', self.curves, self.weights, stat_procs=procs)
        self.assertLessEqual(cut.ratio_error, 0.05)
        kept = itemization.cost(cut.stats, self.weights) / itemization.cost(felstriker.stats, self.weights)
        self.assertLess(kept, 0.75)
        other = item(name='Other Blade', stats=((4, 32), (7, 16)), equip_spells=(200,))
        self.assertEqual(rebalance(other, 'raid', self.curves, self.weights, stat_procs=procs).status, 'no_fit')

    def test_mild_proc_cuts_keep_the_regular_fit(self):
        source_item = item(stats=((4, 40),), equip_spells=(200,))
        procs = itemization.stat_procs(source_item, self.spells, self.durations, {200: (0.0, 0.0, 45000)},
                                       self.weights)
        result = rebalance(source_item, 'dungeon', self.curves, self.weights, stat_procs=procs)
        self.assertNotIn('proc_floor', result.flags)
        self.assertEqual(result.stats, ((4, 36),))

    def test_unpriced_stat_proc_is_flagged(self):
        procs = itemization.stat_procs(item(equip_spells=(205,)), self.spells, self.durations, {}, self.weights)
        self.assertEqual(len(procs), 1)
        missing = itemization.StatProc(1, 2, 0.0, 0.0, 15.0, ((4, 10.0),), None)
        result = rebalance(item(), 'dungeon', self.curves, self.weights, stat_procs=(missing,))
        self.assertIn('stat_proc_unpriced', result.flags)
        self.assertEqual(result.proc_stats, ())

    def test_spell_proc_and_item_proc_rates_are_read(self):
        path = self.root / 'spell_proc.csv'
        path.write_text('SpellId,Chance,ProcsPerMinute,Cooldown\n-200,0,1.5,45000\n-201,20,0,0\n15600,2,1,2000\n',
                        encoding='utf-8')
        self.assertEqual(itemization.read_spell_procs(path),
                         {200: (0.0, 1.5, 45000), 201: (20.0, 0.0, 0), 15600: (2.0, 1.0, 2000)})
        header = ['entry', 'name', 'Quality', 'class', 'subclass', 'InventoryType', 'ItemLevel', 'delay',
                  'spellid_1', 'spelltrigger_1', 'spellppmRate_1', 'spellid_2', 'spelltrigger_2', 'spellppmRate_2',
                  'description']
        items = self.root / 'items.csv'
        items.write_text(','.join(header) + '\n11,Axe,4,2,0,13,60,2600,201,2,1.5,23723,0,0,NULL\n',
                         encoding='utf-8')
        parsed = read_items(items)[0]
        self.assertEqual((parsed.proc_spells, parsed.proc_rates, parsed.delay), ((201,), (1.5,), 2600))


class WeightsFileTests(unittest.TestCase):
    def test_weights_file_is_complete(self):
        weights = Weights.load()
        self.assertEqual((weights.exponent, weights.budget_from_item_level), (1.0, True))
        self.assertEqual((weights.stats[0], weights.stats[1]), (0.07, 0.09))
        self.assertEqual((weights.stat_proc_attempt_interval, weights.stat_proc_chance_factor), (1.5, 1.5))
        for stat in (0, 1, 3, 4, 5, 6, 7, 12, 13, 14, 15, 31, 32, 35, 36, 37, 38, 39, 41, 42, 43, 44, 45, 46, 47, 48):
            self.assertIn(stat, weights.stats)
        self.assertEqual(weights.windows['dungeon'], (-0.06, 0.04))
        self.assertEqual(weights.windows['raid'], (-0.04, 0.06))
        self.assertEqual((weights.min_required_level, weights.max_required_level), (55, 60))
        self.assertEqual(weights.excluded_inventory_types, {28})
        self.assertEqual(weights.weapon_bonus_inventory_types, {21})
        self.assertEqual(weights.weapon_bonus_subclasses, {10})
        self.assertEqual(weights.damage_proc_overrides, {})
        self.assertIn("Adjudicator's Staff", weights.excluded_names)
        self.assertEqual(weights.excluded_families, ('QA',))
        self.assertEqual(weights.rule_overrides, (('Worldforged', 'dungeon'),))
        self.assertNotIn('Bloodforged', weights.excluded_families)
        self.assertEqual((weights.pvp_copy_marker, weights.pvp_copy_prefix), ('Bloodforged', 'Bloodforged '))
        self.assertEqual(weights.bonus_types('Heroic Bloodforged'), set())
        self.assertEqual(weights.copy_own_stats(), {35})
        self.assertEqual(weights.weapon_bonus_stats, (41, 42, 45))
        self.assertEqual(weights.default_calibration_group, 'shared')
        self.assertTrue(Path(itemization.__file__).with_name('weights.json').is_file())


if __name__ == '__main__':
    unittest.main()
