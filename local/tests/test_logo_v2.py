"""Create XP logo system v2 (js/core/logo.js): roles, routing, variants, palette and motion rules.

The logo module has no DOM access, so these tests render it in Node and check the SVG it returns.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGO = (ROOT / "js" / "core" / "logo.js").as_uri()
CSS = (ROOT / "styles" / "createxp.css").read_text(encoding="utf-8")
CREW = ["claude", "copilot", "codex", "gemini", "hydrogen"]
ROLES = {"claude": "claudius", "copilot": "copilot", "codex": "codex", "gemini": "gemini", "hydrogen": "hydrogen"}


def render(expression):
    """Evaluate a JS expression with the logo module imported as `logo` and return its JSON value."""
    script = f"import * as logo from '{LOGO}'; console.log(JSON.stringify({expression}));"
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8",
                         timeout=20, check=True).stdout
    return json.loads(out)


def nodes(states=None):
    states = states or {}
    return [{"agent": agent, "name": agent.title(), "state": states.get(agent, "ready"), "text": "available",
             "href": f"#agents/{agent}"} for agent in CREW]


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to render the logo module")
class LogoRolesAndRouting(unittest.TestCase):
    def hero(self, count=3, crew=None, surge=False):
        args = json.dumps({"nodes": crew if crew is not None else nodes(), "count": count, "surge": surge,
                           "queueHref": "#cxp-inbox"})
        return render(f"logo.heroCore({args})")

    def test_every_role_has_a_named_group(self):
        svg = self.hero()
        for role in ["claudius", "copilot", "codex", "gemini", "hydrogen", "core", "wordmark"]:
            self.assertEqual(svg.count(f'data-role="{role}"'), 1, role)

    def test_each_agent_node_opens_its_office(self):
        svg = self.hero()
        for agent in CREW:
            match = re.search(rf'<a class="xp-node agent-{agent} is-ready" data-role="{ROLES[agent]}" href="([^"]+)"', svg)
            self.assertIsNotNone(match, agent)
            self.assertEqual(match.group(1), f"#agents/{agent}")
            self.assertRegex(svg, rf'aria-label="{agent.title()}, [A-Za-z ]+: available. Open office"')

    def test_core_shows_the_needs_count_and_opens_the_queue(self):
        svg = self.hero(count=3)
        self.assertRegex(svg, r'<a class="xp-layer xp-front xp-core-link" data-role="core" href="#cxp-inbox"')
        self.assertIn('class="xp-core xp-brand xp-overlay has-needs"', svg)
        self.assertIn('<text class="xp-core-count" y="5" text-anchor="middle">3</text>', svg)
        self.assertIn("Open the Needs you queue (3)", svg)
        quiet = self.hero(count=0)
        self.assertNotIn("has-needs", quiet)
        self.assertNotIn("xp-core-count", quiet)
        self.assertNotIn("xp-core-count", quiet)
        self.assertIn(">99+</text>", self.hero(count=250))

    def test_core_opens_the_oldest_item_when_something_waits(self):
        oldest = {"href": "?project=mycoquest-undergrowth&directive=4#hub-directives", "title": "Research spore dispersal"}
        args = json.dumps({"nodes": nodes(), "count": 1, "queueHref": "#cxp-inbox", "oldest": oldest})
        svg = render(f"logo.heroCore({args})")
        self.assertIn(f'data-role="core" href="{oldest["href"].replace("&", "&amp;")}"', svg)
        self.assertIn("CreateXP core: 1 needs you. Open the oldest: Research spore dispersal", svg)
        quiet = render(f"logo.heroCore({json.dumps({'count': 0, 'oldest': oldest})})")
        self.assertIn('data-role="core" href="#cxp-inbox"', quiet)

    def test_the_mark_is_the_directors_artwork(self):
        """Director, 08:28: the logo is the artwork itself; the SVG only adds interaction and light."""
        hero = self.hero()
        self.assertIn('<img class="xp-art-mark" src="/assets/brand/cxp-mark.webp" alt="CreateXP"', hero)
        self.assertIn('<img class="xp-art-word" src="/assets/brand/createxp-wordmark.webp" alt="CREATeXP"', hero)
        self.assertIn('viewBox="0 0 430 275"', hero)  # the overlay sits in the artwork's own pixels
        self.assertIn(">Make technology an experience.</p>", hero)

    def test_surge_marks_the_core(self):
        self.assertIn('class="xp-core xp-brand xp-overlay has-needs surge"', self.hero(count=2, surge=True))

    def test_node_states_become_classes(self):
        states = {"claude": "working", "copilot": "blocked", "codex": "pending", "gemini": "idle", "hydrogen": "offline"}
        svg = self.hero(crew=nodes(states))
        for agent, state in states.items():
            self.assertIn(f'class="xp-node agent-{agent} is-{state}"', svg)

    def test_text_from_records_is_escaped(self):
        crew = nodes()
        crew[0]["name"] = '<img src=x onerror=alert(1)>'
        crew[0]["text"] = 'on "quoted" & <b>'
        svg = self.hero(crew=crew)
        self.assertNotIn("<img src=x", svg)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", svg)
        self.assertIn("on &quot;quoted&quot; &amp; &lt;b&gt;", svg)

    def test_unknown_agents_get_no_node(self):
        crew = nodes() + [{"agent": "gpt", "name": "GPT", "state": "idle", "text": "x", "href": "#agents/gpt"}]
        self.assertNotIn("agent-gpt", self.hero(crew=crew))

    def test_node_hit_areas_are_touch_sized_and_do_not_overlap(self):
        positions = render("logo.NODE_POSITIONS")
        self.assertEqual(sorted(positions), sorted(CREW))
        svg = self.hero()
        radius = float(re.search(r'class="xp-node-hit" r="([\d.]+)"', svg).group(1))
        self.assertGreaterEqual(radius, 26)  # ≥ 44 px when the hero is drawn at 340 px wide or more
        points = list(positions.values())
        for i, a in enumerate(points):
            for b in points[i + 1:]:
                self.assertGreater(((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** .5, 2 * radius)

    def test_brand_assets_exist_with_alpha(self):
        brand = ROOT / "assets" / "brand"
        for name in ("cxp-mark", "cxp-mark-sm", "createxp-wordmark"):
            png = (brand / f"{name}.png").read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(png[25], 6, f"{name}.png is RGBA")  # IHDR colour type 6
            webp = (brand / f"{name}.webp").read_bytes()
            self.assertEqual((webp[:4], webp[8:12]), (b"RIFF", b"WEBP"))
            self.assertTrue(webp[12:16] == b"VP8X" and webp[20] & 0x10 or b"ALPH" in webp[:200], f"{name}.webp has alpha")
        for name in ("cxp-tile.png", "cxp-tile.webp", "cxp-tile-32.png", "cxp-tile-180.png"):
            self.assertGreater((brand / name).stat().st_size, 500, name)
        self.assertTrue(render("logo.appIconDataUri()").endswith("cxp-tile-32.png"))
        self.assertIn('src="/assets/brand/cxp-mark-sm.webp"', render("logo.pillBadge({ label: 'Create XP' })"))

    def test_no_hand_drawn_letters_remain(self):
        markup = render("logo.heroCore({ nodes: [], count: 1 }) + logo.topbarMark() + logo.appIcon() + logo.pillBadge()")
        for drawn in ("data-letter", "xp-outer", "xp-ribbon", "xp-glyph", "xp-chamfer", "xp-face", "xp-inlay", "linearGradient"):
            self.assertNotIn(drawn, markup)

    def test_light_layers_ride_on_the_artwork(self):
        hero = self.hero(count=2)
        for part in ('class="xp-art-glow"', 'class="xp-art-sweep"', 'class="xp-flare"', 'class="xp-dust"', 'class="xp-core-hit" r="35"'):
            self.assertIn(part, hero)
        for old in ("INTERACTIVE WEB EXPERIENCES", "EXPERIENCE DESIGN LAB", "FUTURE TECH"):
            self.assertNotIn(old, hero)

    def test_top_bar_mark_is_the_artwork_with_a_back_glow(self):
        top = render("logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })")
        self.assertIn('<img class="xp-mark-img" src="/assets/brand/cxp-mark-sm.webp" width="66"', top)
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('<span class="xp-backglow" aria-hidden="true"></span>', app)
        self.assertIn('<link rel="apple-touch-icon" href="${logo.ASSETS.touchIcon}">', app)
        for rule in (".xp-backglow {", "@keyframes xpBackglow", ".createxp-hub .brand:hover .xp-backglow"):
            self.assertIn(rule, CSS)

    def test_phone_head_keeps_44px_targets(self):
        """On phones the artwork is drawn at most 290 px wide (430 artwork pixels across)."""
        hero = self.hero()
        node = float(re.search(r'class="xp-node-hit" r="([\d.]+)"', hero).group(1))
        core = float(re.search(r'class="xp-core-hit" r="([\d.]+)"', hero).group(1))
        for radius in (node, core):
            self.assertGreaterEqual(2 * radius * 290 / 430, 44)
        self.assertIn("@media (max-width: 900px) { .cxp-ops-head .xp-core-wrap { max-width: 290px; } }", CSS)

    def test_nodes_are_led_rings(self):
        svg = self.hero()
        self.assertEqual(svg.count('class="xp-node-ring"'), 5)
        self.assertEqual(svg.count('class="xp-node-hit"'), 5)

    def test_gradient_ids_do_not_collide_between_variants_on_one_page(self):
        markup = render("logo.heroCore({ nodes: [], count: 1 }) + logo.topbarMark() + logo.pillBadge()")
        ids = re.findall(r'\bid="([^"]+)"', markup)
        self.assertEqual(len(ids), len(set(ids)))


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]


def contrast(a, b):
    la, lb = sorted([luminance(a), luminance(b)], reverse=True)
    return (la + .05) / (lb + .05)


class Palette(unittest.TestCase):
    def token(self, name):
        return re.search(rf"--{name}:\s*(#[0-9a-fA-F]{{6}})", CSS).group(1)

    def test_volt_and_graphite_are_gone(self):
        self.assertNotIn("196, 240, 77", CSS)
        self.assertNotRegex(CSS.lower(), r"#c4f04d|#14171d|#0d0f13")
        self.assertEqual(self.token("cxp-accent").lower(), "#2ee6f0")
        self.assertEqual(self.token("cxp-bg").lower(), "#070b18")

    def test_text_accent_and_agent_colours_are_readable_on_the_panels(self):
        for panel in ("cxp-panel", "cxp-panel-2"):
            background = self.token(panel)
            for name in ("cxp-text", "cxp-muted", "cxp-faint", "cxp-accent", "cxp-violet-text", "cxp-orange-text",
                         "cxp-info"):
                self.assertGreaterEqual(contrast(self.token(name), background), 4.5, f"{name} on {panel}")
            for agent in CREW:
                self.assertGreaterEqual(contrast(self.token(f"agent-{agent}"), background), 7, f"{agent} on {panel}")

    def test_agent_colours_are_distinct(self):
        colours = [self.token(f"agent-{agent}") for agent in CREW]
        self.assertEqual(len(set(c.lower() for c in colours)), 5)
        self.assertEqual(self.token("agent-claude").lower(), "#f2a37c")   # copper = Claudius
        for agent in CREW:   # white initials on each anodized plate stay readable
            self.assertGreaterEqual(contrast("#ffffff", self.token(f"agent-{agent}-metal")), 7, agent)


class Motion(unittest.TestCase):
    def test_every_ambient_animation_stops_for_reduced_motion(self):
        block = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
        block = block[:block.index("\n}\n")]
        for cls in (".xp-reticle", ".xp-sweep", ".xp-underglow", ".xp-sheen-band", ".xp-trail-pulse",
                    ".xp-spark", ".xp-shock", ".xp-node-halo", ".xp-node-orbit", ".xp-core-ring", ".xp-core-energy"):
            self.assertIn(cls, block)
        self.assertIn(".xp-sheen, .xp-trail-pulse { display: none; }", block)
        sheet = CSS[CSS.index("/* the top-bar mark: bigger, holographic"):]
        sheet = sheet[sheet.index("@media (prefers-reduced-motion: reduce)"):]
        sheet = sheet[:sheet.index("\n}\n")]
        for cls in (".xp-hud-spin", ".xp-hud-sweep", ".xp-code-glyph", ".xp-live", ".xp-commit", ".xp-sheen-band",
                    ".xp-backglow", ".xp-holo-sweep", ".cxp-ticker-track", ".cxp-live-dot"):
            self.assertIn(cls, sheet)
        drafting = CSS[CSS.index("/* drafting motion"):]
        drafting = drafting[drafting.index("@media (prefers-reduced-motion: reduce)"):]
        for cls in (".xp-rib-pulse", ".xp-ring"):
            self.assertIn(cls, drafting[:drafting.index("\n}\n")])
        glass = CSS[CSS.rindex("@media (prefers-reduced-motion: reduce)"):]
        glass = glass[:glass.index("\n}\n")]
        for cls in (".xp-art-glow", ".xp-art-sweep"):
            self.assertIn(cls, glass)
        glass7 = CSS[CSS.index("v7: the mark as crystal neon tubes"):]
        glass7 = glass7[glass7.index("@media (prefers-reduced-motion: reduce)"):]
        glass7 = glass7[:glass7.index("\n}\n")]
        for cls in (".xp-flare path", ".xp-dust", ".cxp-ops-head .xp-core-wrap::before"):
            self.assertIn(cls, glass7)

    def test_background_field_pauses_and_respects_reduced_motion(self):
        field = (ROOT / "js" / "core" / "field.js").read_text(encoding="utf-8")
        for needle in ("document.hidden", "IntersectionObserver", "prefers-reduced-motion", "isConnected",
                       "Math.min(window.devicePixelRatio || 1, 1.5)"):
            self.assertIn(needle, field)
        platform = (ROOT / "js" / "views" / "platform.js").read_text(encoding="utf-8")
        self.assertIn('<canvas class="xp-field" aria-hidden="true"></canvas>', platform)
        self.assertEqual(platform.count("xp-field"), 2)  # only the dashboard head has one, and afterRender mounts it

    def test_logo_is_hub_only(self):
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        block = app[app.index("  if (CXP) {"):app.index("  brand.setAttribute")]
        self.assertIn("logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })", block)
        self.assertIn("logo.appIconDataUri()", block)
        self.assertIn("if (CXP) { renderFooter(); platform.afterRender(); }", app)


if __name__ == "__main__":
    unittest.main()
