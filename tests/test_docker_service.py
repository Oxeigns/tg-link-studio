import unittest
from docker_service import commands

class DockerStartupTest(unittest.TestCase):
    def test_render_runs_website_and_bot(self):
        children = commands({"PORT":"10000","BOT_TOKEN":"test"})
        self.assertEqual([name for name,_ in children],["website","telegram bot"])
        self.assertIn("0.0.0.0:10000",children[0][1])
        self.assertIn("utility.app",children[1][1])
    def test_without_token_website_only(self):
        self.assertEqual(len(commands({})),1)
