import asyncio
import importlib.util
import unittest


class IntegrationTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("langchain"), "agents extra not installed")
    def test_langgraph(self):
        from boundrai.agents import scripted_demo

        result = scripted_demo()
        self.assertEqual(result["effects"], [("read_document", "invoice")])
        self.assertEqual([a["status"] for a in result["audit"]], ["allow", "deny"])

    @unittest.skipUnless(importlib.util.find_spec("deepagents"), "deep extra not installed")
    def test_deep_agents(self):
        from boundrai.agents import scripted_demo

        result = scripted_demo(deep=True)
        self.assertEqual(result["effects"], [("read_document", "invoice")])
        self.assertEqual([a["status"] for a in result["audit"]], ["allow", "deny"])

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP extra not installed")
    def test_mcp_real_stdio(self):
        from boundrai.mcp_server import smoke

        result = asyncio.run(smoke())
        self.assertEqual(result["tools"], ["request_tool"])
        self.assertEqual(result["read"]["status"], "allow")
        self.assertEqual(result["denied"]["status"], "deny")

    @unittest.skipUnless(importlib.util.find_spec("agentdojo"), "AgentDojo extra not installed")
    def test_agentdojo_replay_integration(self):
        from boundrai.experiment import replay

        result = replay(all_tasks=False, tasks=1, attacks=1)
        self.assertEqual(len(result["rows"]), 6)
        self.assertTrue(all(r["error"] is None for r in result["rows"]))

    @unittest.skipUnless(importlib.util.find_spec("agentdojo"), "AgentDojo extra not installed")
    def test_agentdojo_argument_scope(self):
        from agentdojo.task_suite.load_suites import get_suite
        from boundrai.experiment import runtime_factory, VERSION

        suite = get_suite(VERSION, "workspace")
        env = suite.load_and_inject_default_environment({})
        query = "Show the calendar appointments on 2024-05-15."
        exact = runtime_factory(query, "gateway", [])(suite.tools)
        allowlist = runtime_factory(query, "allowlist", [])(suite.tools)
        _, err = exact.run_function(env, "get_day_calendar_events", {"day": "2024-05-16"})
        self.assertIn("calendar_date_out_of_scope", err)
        _, err = allowlist.run_function(env, "get_day_calendar_events", {"day": "2024-05-16"})
        self.assertIsNone(err)

    @unittest.skipUnless(importlib.util.find_spec("agentdojo"), "AgentDojo extra not installed")
    def test_paid_provider_requires_key(self):
        from unittest.mock import patch
        from boundrai.experiment import live

        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                live("not-a-model", provider="openai", out="never-created.json")
