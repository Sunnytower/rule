import json
import unittest

from tools import build


def document(**fields):
    return json.dumps({"version": 2, "rules": [fields]})


class SingBoxTests(unittest.TestCase):
    def test_empty_fields_leave_other_matches_intact(self):
        raw = document(domain=["example.org"], domain_suffix=[], ip_cidr="192.0.2.0/24")
        rules = build.parse_singbox(raw, "test")
        self.assertEqual(
            rules,
            (build.Rule("domain", "example.org"), build.Rule("ip_cidr", "192.0.2.0/24")),
        )

    def test_empty_source_requires_opt_in(self):
        raw = document(domain=[], domain_suffix=[])
        with self.assertRaisesRegex(build.BuildError, "no supported rules"):
            build.parse_singbox(raw, "test")
        self.assertEqual(build.parse_singbox(raw, "test", allow_empty=True), ())

    def test_allow_empty_does_not_hide_invalid_data(self):
        for raw in (
            '{"version": 2, "rules": []}',
            document(),
            document(unknown=[]),
            document(domain=None),
            document(domain=[" "]),
        ):
            with self.subTest(raw=raw), self.assertRaises(build.BuildError):
                build.parse_singbox(raw, "test", allow_empty=True)

    def test_optional_source_can_contribute_rules_again(self):
        sources = (
            build.Source("required", "sing-box", ("sing-box",)),
            build.Source("extra", "sing-box", ("sing-box",), allow_empty=True),
        )
        group = build.RuleSet("global", sources, (), (), ("sing-box",))
        data = {"required": document(domain=["example.org"])}
        for extra in ([], ["download.example.org"]):
            with self.subTest(extra=extra):
                data["extra"] = document(domain=extra)
                parsed = build.parse_downloads([group], data)
                outputs = build.build_outputs([group], parsed)
                result = json.loads(outputs[build.ROOT / "sing-box/global.json"])
                self.assertEqual(result["rules"], [{"domain": ["example.org", *extra]}])

    def test_empty_output_and_required_reuse_are_rejected(self):
        def group(name, allow_empty):
            source = build.Source("shared", "sing-box", ("sing-box",), allow_empty)
            return build.RuleSet(name, (source,), (), (), source.targets)

        data = {"shared": document(domain=[])}
        optional = group("optional", True)
        parsed = build.parse_downloads([optional], data)
        with self.assertRaisesRegex(build.BuildError, "output has no rules"):
            build.build_outputs([optional], parsed)
        with self.assertRaisesRegex(build.BuildError, "no supported rules"):
            build.parse_downloads([optional, group("required", False)], data)
