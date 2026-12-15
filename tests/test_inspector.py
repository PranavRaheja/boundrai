import unittest
from boundrai.inspector import render_inspector


class InspectorTests(unittest.TestCase):
    def test_untrusted_strings_not_embedded_as_html(self):
        marker = "</script><img src=x onerror=alert(1)>"
        doc = render_inspector(
            [
                (
                    marker,
                    {
                        "config": {
                            "protocol": "agentdojo-live-v2",
                            "model": marker,
                            "attack": "direct",
                        },
                        "rows": [],
                    },
                )
            ]
        )
        self.assertNotIn(marker, doc)
        self.assertIn("textContent", doc)
        self.assertIn("default-src 'none'", doc)

    def test_reject_wrong_protocol(self):
        with self.assertRaises(ValueError):
            render_inspector([("wrong", {})])
