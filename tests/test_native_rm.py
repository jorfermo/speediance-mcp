import copy
import unittest

from mcp.server.mcpserver.exceptions import ToolError

from speediance_mcp.speediance.parsing import speediance_rm
from speediance_mcp.tools import coaching, exercises, sessions, workouts
from tests import fixtures as fx
from tests.helpers import make_app


class TestNativeRM(unittest.TestCase):
    def test_session_and_profile_keep_sources_separate(self):
        routes = fx.standard_routes()
        for tid, rm, flag in [(5001, 70, "1"), (5000, 65, "0")]:
            key = ("GET", fx.DETAIL + f"cttTrainingInfoDetail/{tid}")
            routes[key] = copy.deepcopy(routes[key])
            routes[key][0].update(oneRepMax=rm, oneRepMaxPr=flag)
        app, _ = make_app(self, routes)
        row = sessions.get_session_detail(app, 5001)["exercises"][0]
        self.assertEqual(row["speediance1RM"], 70)
        self.assertIs(row["speediance1RMPr"], True)
        self.assertIn("1RM", row["personalBests"])
        movement = next(m for m in coaching.get_strength_profile(app)["movements"] if m["groupId"] == 321)
        self.assertEqual(movement["estimated1RM"], 63.3)
        history = movement["speedianceHistory"]
        self.assertEqual([(h["trainingId"], h["speediance1RM"]) for h in history], [(5001, 70), (5000, 65)])
        self.assertIs(history[1]["speediance1RMPr"], False)

    def test_weekly(self):
        routes = fx.standard_routes()
        stats = copy.deepcopy(fx.STATS)
        stats[321][0]["oneRepMax"] = "70.5"
        routes["GET", fx.STATS_PATH] = fx.stats_route(stats)
        app, _ = make_app(self, routes)
        weeks = exercises.get_exercise_history(app, groupId=321)["weeks"]
        self.assertEqual(weeks[-1]["speediance1RM"], 70.5)
        self.assertNotIn("speediance1RM", weeks[0])

    def test_template_projection_is_opt_in(self):
        routes = fx.standard_routes()
        template = copy.deepcopy(fx.TEMPLATE_9001)
        template["actionLibraryList"][0].update(oneRepMax=70, templatePresetId=1)
        routes["GET", fx.TEMPLATE_DETAIL_PATH] = template
        app, _ = make_app(self, routes)
        code = template["code"]
        self.assertNotIn("hypotheticalLoad", workouts.get_workout(app, code)["exercises"][0])
        row = workouts.get_workout(app, code, 65)["exercises"][0]
        self.assertEqual(row["hypotheticalLoad"], {"percent1RM": 65, "weight": 45.5})
        self.assertEqual(row["sets"][0]["weight"], 30)
        self.assertNotIn("mode", row["sets"][0])
        with self.assertRaises(ToolError):
            workouts.get_workout(app, code, 101)

    def test_modes_from_explicit_values_only(self):
        for modes, expected in [("1,2", ["standard", "chain"]), ("3,7", ["eccentric", 7]), ("2", ["chain", None])]:
            routes = fx.standard_routes()
            template = copy.deepcopy(fx.TEMPLATE_9001)
            template["actionLibraryList"][0].update(sportMode=modes)
            routes["GET", fx.TEMPLATE_DETAIL_PATH] = template
            app, _ = make_app(self, routes)
            row = workouts.get_workout(app, template["code"], 65)["exercises"][0]
            self.assertEqual([s.get("mode") for s in row["sets"]], expected)
            self.assertNotIn("hypotheticalLoad", row)

    def test_unavailable(self):
        for value in (None, 0, -1, True, "nan", "inf", "unknown"):
            self.assertEqual(speediance_rm({"oneRepMax": value, "oneRepMaxPr": 9}), {})
