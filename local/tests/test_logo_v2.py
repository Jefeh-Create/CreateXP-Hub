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
        self.assertIn('class="xp-core xp-brand has-needs"', svg)
        self.assertIn('<text class="xp-core-count" y="5" text-anchor="middle">3</text>', svg)
        self.assertIn("Open the Needs you queue (3)", svg)
        quiet = self.hero(count=0)
        self.assertNotIn("has-needs", quiet)
        self.assertNotIn("xp-core-count", quiet)
        self.assertIn("xp-core-energy", quiet)
        self.assertIn(">99+</text>", self.hero(count=250))

    def test_core_opens_the_oldest_item_when_something_waits(self):
        oldest = {"href": "?project=mycoquest-undergrowth&directive=4#hub-directives", "title": "Research spore dispersal"}
        args = json.dumps({"nodes": nodes(), "count": 1, "queueHref": "#cxp-inbox", "oldest": oldest})
        svg = render(f"logo.heroCore({args})")
        self.assertIn(f'data-role="core" href="{oldest["href"].replace("&", "&amp;")}"', svg)
        self.assertIn("CreateXP core: 1 needs you. Open the oldest: Research spore dispersal", svg)
        quiet = render(f"logo.heroCore({json.dumps({'count': 0, 'oldest': oldest})})")
        self.assertIn('data-role="core" href="#cxp-inbox"', quiet)

    def test_the_mark_follows_the_reference_silhouette(self):
        """Director, 08:18: an open P hook tucked round the X (no closed bowl, no stem) and a compact C."""
        svg = self.hero()
        p_path = re.search(r'<path class="xp-outer" d="(M221[^"]*)"', svg).group(1)
        self.assertEqual(p_path, "M221 59 H250 A41 41 0 0 1 250 141 H206")
        self.assertNotIn("V52", svg)  # the old tall P stem
        self.assertIn('d="M140.3 96.4 A35 35 0 1 0 137.7 143.6"', svg)

    def test_surge_marks_the_core(self):
        self.assertIn('class="xp-core xp-brand has-needs surge"', self.hero(count=2, surge=True))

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
        self.assertNotIn("<img", svg)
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

    def test_variants_are_hand_built_svg_without_raster_images(self):
        variants = render("{ hero: logo.heroCore({ nodes: [], count: 0 }), top: logo.topbarMark(), icon: logo.appIcon(),"
                          " pill: logo.pillBadge({ label: 'Create XP' }), uri: logo.appIconDataUri(), cap: logo.breakdownCaption() }")
        for name, markup in variants.items():
            self.assertNotRegex(markup, r"<image|\.png|\.jpe?g|base64", name)
        self.assertTrue(variants["icon"].startswith('<svg xmlns="http://www.w3.org/2000/svg"'))
        self.assertTrue(variants["uri"].startswith("data:image/svg+xml,"))
        self.assertIn('aria-hidden="true"', variants["top"])
        self.assertIn('role="img" aria-label="Create XP"', variants["pill"])
        self.assertIn("CREAT<i>e</i><span>XP</span>", variants["pill"])
        for meaning in ["Creation", "Interactive connection", "Experience / performance"]:
            self.assertIn(meaning, variants["cap"])

    def test_the_mark_is_crystal_neon_glass_with_no_metal_or_texture(self):
        """Director, 07:21: letters and animation like the video, no textured or filled metal."""
        markup = render("logo.heroCore({ nodes: [], count: 1 }) + logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })"
                        " + logo.appIcon() + logo.pillBadge()")
        for retired in ("weave", "gloss", "vinyl", "xp-wire", "xp-holo", "xp-glass", "xp-chamfer", "xp-face", "xp-grain",
                        "xp-groove", "xp-inlay", "xp-outline", "-steel", "-hatch"):
            self.assertNotIn(retired, markup)
        top = render("logo.topbarMark()")
        for layer in ('class="xp-outer"', 'class="xp-gapline"', 'class="xp-inner"', 'class="xp-core-dark"', 'class="xp-tint"', 'class="xp-hot"'):
            self.assertIn(layer, top)
        # The favicon carries its own styling: every ribbon path has its stroke in attributes.
        icon = render("logo.appIcon()")
        self.assertNotIn("<style", icon)
        for path in re.findall(r'<path class="xp-[a-z-]+"[^>]*>', icon):
            self.assertIn('stroke="', path)
            self.assertIn('fill="none"', path)
        # The X arms are cut flat like prisms (clipped to the cap height).
        self.assertIn('clip-path="url(#xph-xcut)"', render("logo.heroCore({ nodes: [], count: 0 })"))

    def test_hero_is_the_cxp_brand_core_from_the_reference(self):
        """Director, 07:10: the reference animation's CXP mark and CREATeXP wordmark, in the Hub's style."""
        hero = self.hero(count=2)
        for letter in ("c", "x", "p"):
            self.assertIn(f'data-letter="{letter}"', hero)
        for part in ('class="xp-monogram"', 'class="xp-light-sweep"', 'class="xp-trail-front"', 'class="xp-trail-back"',
                     'class="xp-outer"', 'class="xp-inner"', 'class="xp-bloom"', 'class="xp-streak"', 'class="xp-flare"',
                     'class="xp-dust"', 'class="xp-ring-details"'):
            self.assertIn(part, hero)
        self.assertRegex(hero, r"<tspan[^>]*>CREAT</tspan><tspan[^>]*>e</tspan><tspan[^>]*>XP</tspan>")
        # Director, 08:18: the Hub uses Create XP's own line, and only that line.
        self.assertIn(">Make technology an experience.</text>", hero)
        for old in ("INTERACTIVE WEB EXPERIENCES", "EXPERIENCE DESIGN LAB", "FUTURE TECH"):
            self.assertNotIn(old, hero)
        # The stacked block emblem, the blueprint sheet and the in-logo telemetry are retired.
        for retired in ("xp-glyph-face", "xp-sheet", "OVERALL WIDTH", "xp-telemetry", "xp-now-building", "xp-commits"):
            self.assertNotIn(retired, hero)

    def test_top_bar_mark_is_holographic_with_a_back_glow(self):
        top = render("logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })")
        for part in ('class="xp-mark-compact is-holo"', 'class="xp-light-sweep"', 'width="66"'):
            self.assertIn(part, top)
        self.assertNotIn("xp-light-sweep", render("logo.topbarMark()"))
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('<span class="xp-backglow" aria-hidden="true"></span>', app)
        for rule in (".xp-backglow {", "@keyframes xpBackglow", ".createxp-hub .brand:hover .xp-backglow"):
            self.assertIn(rule, CSS)

    def test_phone_head_keeps_44px_targets(self):
        """On phones the brand core is drawn at most 280 px wide (360 units across)."""
        hero = self.hero()
        node = float(re.search(r'class="xp-node-hit" r="([\d.]+)"', hero).group(1))
        core = float(re.search(r'class="xp-core-hit" r="([\d.]+)"', hero).group(1))
        for radius in (node, core):
            self.assertGreaterEqual(2 * radius * 280 / 360, 44)
        self.assertIn(".cxp-ops-head .xp-core-wrap { max-width: 280px; }", CSS)

    def test_nodes_are_sockets_with_led_rings(self):
        svg = self.hero()
        self.assertEqual(svg.count('class="xp-node-socket"'), 5)
        self.assertEqual(svg.count('class="xp-node-ring"'), 5)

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
        for cls in (".xp-streak", ".xp-light-sweep", ".xp-sparkle", ".xp-flare path", ".xp-dust",
                    ".cxp-ops-head .xp-core-wrap::before"):
            self.assertIn(cls, glass)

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
