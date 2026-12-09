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
            self.assertIn(f'aria-label="{agent.title()}: available. Open office"', svg)

    def test_core_shows_the_needs_count_and_opens_the_queue(self):
        svg = self.hero(count=3)
        self.assertRegex(svg, r'<a class="xp-layer xp-front xp-core-link" data-role="core" href="#cxp-inbox"')
        self.assertIn('class="xp-core xp-sheet xp-studio has-needs"', svg)
        self.assertIn('<text class="xp-core-count" y="5" text-anchor="middle">3</text>', svg)
        self.assertIn("Open the Needs you queue (3)", svg)
        quiet = self.hero(count=0)
        self.assertNotIn("has-needs", quiet)
        self.assertNotIn("xp-core-count", quiet)
        self.assertIn("xp-core-energy", quiet)
        self.assertIn(">99+</text>", self.hero(count=250))

    def test_surge_marks_the_core(self):
        self.assertIn('class="xp-core xp-sheet xp-studio has-needs surge"', self.hero(count=2, surge=True))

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

    def test_compact_marks_are_machined_metal_with_light_inlays(self):
        """Director, 2026-12-09: no 3D textile (06:20), a metallic, technological look (06:30)."""
        markup = render("logo.heroCore({ nodes: [], count: 1 }) + logo.topbarMark() + logo.appIcon() + logo.pillBadge()")
        for retired in ("weave", "gloss", "vinyl", "xp-wire", "xp-holo", "xp-scan\"", "xp-body", "xp-glass"):
            self.assertNotIn(retired, markup)
        top = render("logo.topbarMark()")
        for layer in ('class="xp-outline"', 'class="xp-chamfer"', 'class="xp-face"', 'class="xp-groove"', 'class="xp-inlay"'):
            self.assertIn(layer, top)
        # The favicon carries its own styling: every ribbon path has its stroke in attributes.
        icon = render("logo.appIcon()")
        self.assertNotIn("<style", icon)
        for path in re.findall(r'<path class="xp-[a-z]+"[^>]*>', icon):
            self.assertIn('stroke="', path)
            self.assertIn('fill="none"', path)

    def test_hero_is_the_studio_emblem_not_a_blueprint(self):
        """Director, 06:52: match the work Create XP does (experiences, games, software, an AI crew)."""
        args = json.dumps({"nodes": nodes(), "count": 2,
                           "telemetry": {"left": ["STUDIO LIVE", "BUILD abc1234 · CLEAN"], "right": ["NEEDS YOU 2"]},
                           "nowBuilding": {"title": "QA review of the shell", "agent": "codex", "agentName": "Codex / Dot",
                                           "project": "MycoHub", "status": "Active", "href": "?project=mycohub#hub-assignments"}})
        hero = render(f"logo.heroCore({args})")
        for part in ('class="xp-stage"', 'class="xp-floor"', 'class="xp-hud"', 'class="xp-code"', 'class="xp-telemetry"',
                     'class="xp-rib-back"', 'class="xp-rib-front"', 'class="xp-merges"', 'class="xp-commits"',
                     'class="xp-checker"', 'class="xp-faces"', 'class="xp-edges"', 'class="xp-sheen-band"'):
            self.assertIn(part, hero)
        letters = re.findall(r'<text class="xp-glyph xp-glyph-face" x="[\d.]+" y="[\d.]+" text-anchor="middle"[^>]*>([A-Z])</text>', hero)
        self.assertEqual("".join(letters), "CREATEXP")
        # Blueprint/drafting motifs are gone.
        for drafting in ("OVERALL WIDTH", "FRONT ELEVATION", "DETAIL A", "SCALE 1:1", "SHEET 01", "xp-callouts", "xp-title-block", "xp-dims"):
            self.assertNotIn(drafting, hero)
        # Telemetry is exactly what the caller passed (no invented numbers).
        self.assertIn(">STUDIO LIVE<", hero)
        self.assertIn(">NEEDS YOU 2<", hero)
        # Crew labels and the Now building card (a link to the assignment).
        for name, focus in (("CLAUDE", "ENGINEERING"), ("COPILOT", "ENGINEERING SUPPORT"), ("CODEX", "QA"),
                            ("GEMINI", "RESEARCH"), ("HYDROGEN", "AUTOMATION")):
            self.assertRegex(hero, rf">{name} . {focus}</text>")
        self.assertIn('<a class="xp-now-building" href="?project=mycohub#hub-assignments"', hero)
        self.assertIn(">NOW BUILDING<", hero)
        quiet = render("logo.heroCore({ nodes: [], count: 0 })")
        self.assertIn("Nothing in progress", quiet)
        self.assertNotIn('<a class="xp-now-building"', quiet)

    def test_top_bar_mark_is_holographic_with_a_back_glow(self):
        top = render("logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })")
        for part in ('class="xp-mark-compact is-holo"', 'class="xp-holo-film"', 'class="xp-holo-sweep"', 'width="66"'):
            self.assertIn(part, top)
        self.assertNotIn("xp-holo-film", render("logo.topbarMark()"))
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('<span class="xp-backglow" aria-hidden="true"></span>', app)
        for rule in (".xp-backglow {", "@keyframes xpBackglow", ".createxp-hub .brand:hover .xp-backglow"):
            self.assertIn(rule, CSS)

    def test_phone_crop_keeps_44px_targets_and_every_node(self):
        box = [float(v) for v in render("logo.VIEWBOX.compact").split()]
        positions = render("logo.NODE_POSITIONS")
        radius = float(re.search(r'class="xp-node-hit" r="([\d.]+)"', self.hero()).group(1))
        for agent, at in positions.items():
            self.assertTrue(box[0] <= at["x"] - 10 and at["x"] + 10 <= box[0] + box[2], agent)
            self.assertTrue(box[1] <= at["y"] - 10 and at["y"] + 10 <= box[1] + box[3], agent)
        # On a 360 px phone the page and hero padding leave about 300 px for the sheet.
        self.assertGreaterEqual(2 * radius * 300 / box[2], 44)
        core = float(re.search(r'class="xp-core-hit" r="([\d.]+)"', self.hero()).group(1))
        self.assertGreaterEqual(2 * core * 300 / box[2], 44)
        self.assertIn('class="xp-node-short"', self.hero())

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
        sheet = CSS[CSS.rindex("@media (prefers-reduced-motion: reduce)"):]
        sheet = sheet[:sheet.index("\n}\n")]
        for cls in (".xp-hud-spin", ".xp-hud-sweep", ".xp-code-glyph", ".xp-live", ".xp-commit", ".xp-sheen-band",
                    ".xp-backglow", ".xp-holo-sweep", ".cxp-ticker-track", ".cxp-live-dot"):
            self.assertIn(cls, sheet)
        drafting = CSS[CSS.index("/* drafting motion"):]
        drafting = drafting[drafting.index("@media (prefers-reduced-motion: reduce)"):]
        for cls in (".xp-rib-pulse", ".xp-ring"):
            self.assertIn(cls, drafting[:drafting.index("\n}\n")])

    def test_background_field_pauses_and_respects_reduced_motion(self):
        field = (ROOT / "js" / "core" / "field.js").read_text(encoding="utf-8")
        for needle in ("document.hidden", "IntersectionObserver", "prefers-reduced-motion", "isConnected",
                       "Math.min(window.devicePixelRatio || 1, 1.5)"):
            self.assertIn(needle, field)
        platform = (ROOT / "js" / "views" / "platform.js").read_text(encoding="utf-8")
        self.assertIn('<canvas class="xp-field" aria-hidden="true"></canvas>', platform)
        self.assertEqual(platform.count("xp-field"), 2)  # only the Studio hero has one, and afterRender mounts it

    def test_logo_is_hub_only(self):
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        block = app[app.index("  if (CXP) {"):app.index("  brand.setAttribute")]
        self.assertIn("logo.topbarMark('xpt', { width: 66, height: 38 }, { holo: true })", block)
        self.assertIn("logo.appIconDataUri()", block)
        self.assertIn("if (CXP) { renderFooter(); platform.afterRender(); }", app)


if __name__ == "__main__":
    unittest.main()
