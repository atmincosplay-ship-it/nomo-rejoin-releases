from unittest import TestCase
import nomo_rejoin_dev as app


class BoostSettings(TestCase):
    field = "pet_mut_xpteam_boosts"
    pet = "{a29b4005-d876-405e-b751-fd1643a9aac0}"

    def test_empty_selection_accepts_master_while_preserving_team(self):
        master = {self.field: {"Medium Pet Toy [Passive Boost]": True}, "team1": []}
        for selection in ([], ["Small Pet Toy [Passive Boost]"]):
            local = {self.field: selection, "team1": [self.pet]}
            result, saved = app._exo_build_identity_safe_master(master, local)
            self.assertEqual(result[self.field], master[self.field])
            self.assertEqual(result["team1"], [self.pet])
            self.assertEqual(saved, app._exo_collect_pet_identity(result))

    def test_uuid_and_unknown_team_conflicts_still_block(self):
        for field, value in [(self.field, [self.pet]), ("team1", [])]:
            with self.assertRaisesRegex(ValueError, "Team conflicts"):
                app._exo_build_identity_safe_master({field: {"setting": True}}, {field: value})

    def test_mutation_name_settings_and_pet_teams(self):
        for field in ("pet_mutation_team_list", "pet_mut_xpteam_petlist"):
            master = {field: {"Rainbow Elephant": True}, "team1": []}
            for previous in ([], ["Mimic Octopus"], {"Other": True}):
                result, saved = app._exo_build_identity_safe_master(
                    master, {field: previous, "team1": [self.pet]})
                self.assertEqual(result[field], master[field])
                self.assertEqual(saved, {("team1",): [self.pet]})
                self.assertEqual(saved, app._exo_collect_pet_identity(result))
            with self.assertRaisesRegex(ValueError, "Team conflicts"):
                app._exo_build_identity_safe_master(master, {field: [self.pet]})
