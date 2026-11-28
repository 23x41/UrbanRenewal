#!/usr/bin/env python3
"""
URBAN RENEWAL  -  Ridgeport, 1958-1967
A satirical strategy game about a tycoon who tries to swallow a city whole,
and a city that pushes back.

Run:   python3 urban_renewal.py
Needs: pygame  (pip install pygame)
"""
import math
import random
import sys

import pygame

try:
    from sound import Audio
except Exception:  # audio is optional
    class Audio:
        ok = music_on = sfx_on = False

        def __getattr__(self, name):
            return lambda *a, **k: None

# --------------------------------------------------------------------------
# Layout & palette
# --------------------------------------------------------------------------
W, H = 1366, 820
FPS = 60
TILE = 28
COLS, ROWS = 32, 22
MAP_X, MAP_Y = 8, 68
MAP_W, MAP_H = COLS * TILE, ROWS * TILE
PANEL_X = MAP_X + MAP_W + 10
PANEL_W = W - PANEL_X - 8
LOG_Y = MAP_Y + MAP_H + 8
LOG_H = H - LOG_Y - 8
MAX_TURNS = 40
AP_PER_TURN = 3
CITY = "Ridgeport"

BG = (10, 12, 20)
PANEL = (20, 24, 38)
PANEL2 = (30, 36, 56)
LINE = (54, 62, 92)
TEXT = (222, 226, 236)
DIM = (130, 140, 165)
GOLD = (236, 190, 90)
RED = (232, 86, 86)
GREEN = (110, 210, 140)
TEAL = (90, 200, 200)
BLUE = (110, 160, 240)
PURPLE = (180, 130, 230)
ORANGE = (240, 150, 70)


def clamp(v, lo=0, hi=100):
    return lo if v < lo else hi if v > hi else v


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, int(x * f))) for x in c)


_FONTS = {}


def F(size, bold=False):
    k = (size, bold)
    if k not in _FONTS:
        _FONTS[k] = pygame.font.SysFont("dejavusans,liberationsans,freesans,arial", size, bold=bold)
    return _FONTS[k]


def text(surf, s, pos, size=14, col=TEXT, bold=False, anchor="topleft", shadow=False):
    img = F(size, bold).render(str(s), True, col)
    r = img.get_rect(**{anchor: pos})
    if shadow:
        sh = F(size, bold).render(str(s), True, (0, 0, 0))
        surf.blit(sh, r.move(1, 1))
        surf.blit(sh, r.move(2, 2))
    surf.blit(img, r)
    return r


def wrap(s, size, width, bold=False):
    f = F(size, bold)
    out = []
    for para in s.split("\n"):
        line = ""
        for w in para.split(" "):
            t = (line + " " + w).strip()
            if f.size(t)[0] <= width:
                line = t
            else:
                if line:
                    out.append(line)
                line = w
        out.append(line)
    return out


def text_block(surf, s, x, y, width, size=14, col=TEXT, spacing=4, bold=False):
    for ln in wrap(s, size, width, bold):
        text(surf, ln, (x, y), size, col, bold)
        y += size + spacing
    return y


def bar(surf, rect, val, col, back=(40, 46, 68)):
    pygame.draw.rect(surf, back, rect, border_radius=3)
    if val > 0:
        r = pygame.Rect(rect.x, rect.y, max(2, int(rect.w * clamp(val) / 100)), rect.h)
        pygame.draw.rect(surf, col, r, border_radius=3)


def box(surf, rect, col=PANEL, border=LINE, radius=8):
    pygame.draw.rect(surf, col, rect, border_radius=radius)
    if border:
        pygame.draw.rect(surf, border, rect, 1, border_radius=radius)


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
# key, name, faction, seed(col,row), color, height range, cohesion, prosperity, population, flavor
DISTRICT_DEFS = [
    ("gilded", "Gilded Heights", "Old Money Wasps", (5, 4), (214, 178, 96), (6, 16), 70, 90, 40,
     "Anglo-Saxon Protestant elite behind iron gates. Old wealth, country clubs, and inherited power."),
    ("collegium", "Collegium", "Jewish Academics", (15, 3), (120, 160, 235), (10, 24), 65, 70, 60,
     "Universities, law firms, and civil-liberties groups. A historically Jewish intellectual bloc."),
    ("northgate", "Northgate", "Black Artists", (26, 4), (190, 120, 225), (6, 14), 60, 45, 50,
     "Lofts, jazz clubs, and community galleries. A vibrant Black creative scene pushing for recognition."),
    ("lantern", "Lantern Market", "Latino Merchants", (4, 11), (235, 125, 80), (8, 16), 80, 55, 80,
     "Family bodegas, mutual-aid societies, and a market older than City Hall. A Latino commercial heart."),
    ("midtown", "Midtown", "Asian Professionals", (16, 10), (200, 205, 222), (20, 46), 40, 80, 70,
     "Glass towers, tech firms, and the Central Transit Hub. A rising Asian professional class."),
    ("ironworks", "Ironworks", "White Working Class", (27, 11), (165, 165, 178), (8, 18), 85, 40, 90,
     "Foundries and union halls. They strike together and they vote together — the white labor bloc."),
    ("harbor", "Harbor Row", "Caribbean Dockers", (6, 19), (80, 175, 205), (6, 14), 80, 40, 70,
     "Cranes, fish markets, and generations of Afro-Caribbean dockworker families."),
    ("riverside", "Riverside Flats", "South Asian Families", (16, 19), (110, 205, 130), (8, 16), 75, 35, 100,
     "Dense rowhouses, mosques and temples, and fiercely loyal block associations. A South Asian enclave."),
    ("eastmarsh", "Eastmarsh", "Muslim Tenants", (27, 19), (210, 195, 95), (6, 12), 70, 25, 80,
     "Low rent in the shadow of the power station. An overlooked Muslim tenant community."),
]
START_INF = {"gilded": 30, "collegium": 15, "northgate": 5, "lantern": 5, "midtown": 20,
             "ironworks": 0, "harbor": 5, "riverside": 5, "eastmarsh": 0}

# key, name, district, preferred tile, cost, fee, desc
UTIL_DEFS = [
    ("water", "Municipal Waterworks", "lantern", (6, 14), 60, 5,
     "Every tap in the city runs through these filters."),
    ("power", "Eastmarsh Power Station", "eastmarsh", (28, 20), 75, 6,
     "Coal turbines that light every window. Owning it lets you order blackouts."),
    ("transit", "Central Transit Hub", "midtown", (16, 11), 55, 4,
     "Streetcars and buses. Control the routes and you control who gets to work."),
    ("waste", "Sanitation Depot", "ironworks", (25, 12), 40, 3,
     "Garbage trucks and incinerators. Unglamorous, essential and cheap."),
]

PHASES = {
    1: ("THE ADVISOR", "Stable / Traditional"),
    2: ("THE ARCHITECT", "Fragmented / Tense"),
    3: ("THE OWNER", "Dependent / Stagnant"),
    4: ("THE SOVEREIGN", "Collapsing"),
}

ACTIONS = [
    dict(id="gala", name="Charity Gala", phase=1, maxphase=4, target="district", cost=5, ap=1,
         desc="Throw a glittering fundraiser here. +8 Influence (+14 in Gilded Heights), +3 Legitimacy."),
    dict(id="endow", name="Endow Institute", phase=1, maxphase=4, target="district", cost=10, ap=1,
         desc="Fund a library, clinic or lecture chair. +8 Influence (+15 in Collegium), +4 Cohesion, "
              "+2 Prosperity, +2 Legitimacy."),
    dict(id="candidate", name="Back Candidate", phase=1, maxphase=4, target="district", cost=8, ap=1,
         desc="Quietly bankroll a friendly council candidate. +12 Influence, +3 Heat. "
              "A district's council seat is yours at 60+ Influence."),
    dict(id="calm", name="Calm Streets", phase=1, maxphase=4, target="district", cost=8, ap=1,
         desc="Hire mediators, sponsor block parties, pay for repairs. -20 Unrest, +3 Cohesion, +2 Legitimacy."),
    dict(id="masterplan", name="Master Plan", phase=1, maxphase=1, target="global", cost=25, ap=2,
         desc="Have the Faculty draft a grand 'Modernization Plan' with the Old Guard's blessing. "
              "Requires 50+ Influence in Gilded Heights and Collegium. +15 Legitimacy. Advances to Phase II."),
    dict(id="buyprop", name="Buy Property", phase=2, maxphase=4, target="district", cost=0, ap=1,
         desc="Buy up blocks through intermediaries. +10% Property (quarterly income), +3 Prosperity, "
              "-5 Cohesion, +3 Unrest. Price scales with Prosperity and is halved after Rezoning."),
    dict(id="rezone", name="Rezone Blocks", phase=2, maxphase=4, target="district", cost=6, ap=1,
         desc="Redraw zoning lines straight through the neighborhood. -12 Cohesion, +6 Unrest, +4 Heat. "
              "Property is half price here for 3 quarters. Requires 35+ Influence."),
    dict(id="tower", name="Luxury Tower", phase=2, maxphase=4, target="district", cost=30, ap=2,
         desc="Raze a block, raise a glass tower. +15 Prosperity, -15 Cohesion, +$3/quarter. Displaces "
              "residents into a neighboring district (+12 Unrest there). Requires 20% Property."),
    dict(id="discord", name="Sow Discord", phase=2, maxphase=4, target="district", cost=4, ap=1,
         desc="Plant stories that a neighboring district is getting rich off this one's taxes. "
              "-10 Cohesion and +6 Unrest in both. +4 Heat."),
    dict(id="shell", name="Shell Company", phase=2, maxphase=4, target="global", cost=15, ap=1,
         desc="Add another layer of holding companies. -8 Heat now; all future Heat gains reduced 15% "
              "(max 3 shells)."),
    dict(id="pr", name="PR Campaign", phase=2, maxphase=4, target="global", cost=12, ap=1,
         desc="Your Faculty allies publish op-eds on 'Efficiency through Partnership'. +10 Legitimacy, "
              "-5 Heat. Requires 40+ Influence in Collegium."),
    dict(id="newspaper", name="Buy Newspaper", phase=2, maxphase=4, target="global", cost=40, ap=2,
         desc="Acquire The Daily Ledger. -15 Heat, and investigative exposés become half as likely. Once only."),
    dict(id="emergency", name="Emergency Mgmt", phase=2, maxphase=2, target="global", cost=10, ap=2,
         desc="Use the chaos you created to demand 'streamlined' city management. Requires average "
              "Cohesion 55 or less and Property in 4+ districts. Advances to Phase III."),
    dict(id="acquire", name="Acquire Utility", phase=3, maxphase=4, target="utility", cost=0, ap=2,
         desc="Privatize this utility into your syndicate. The city pays you its service fee every quarter. "
              "Without 4+ council seats it costs 50% more and +15 Heat."),
    dict(id="blackout", name="Blackout", phase=3, maxphase=4, target="district", cost=3, ap=1,
         desc="'Scheduled grid maintenance.' Lights out for 2 quarters: -30 Unrest, -10 Cohesion, "
              "-8 Prosperity, and the district can't organize. +8 Heat, -6 Legitimacy. Requires Power Station."),
    dict(id="ratehike", name="Rate Hike", phase=3, maxphase=4, target="district", cost=0, ap=1,
         desc="Raise utility rates here. Gain cash (more with more utilities and people). -5 Prosperity, "
              "+10 Unrest, -2 Legitimacy. Requires a utility."),
    dict(id="bribe", name="Buy Councillor", phase=3, maxphase=4, target="district", cost=25, ap=1,
         desc="Put the district's councillor on retainer. The seat is yours regardless of Influence. +14 Heat. "
              "If the district's Unrest reaches 80+, residents may recall them."),
    dict(id="shortage", name="Engineer Shortage", phase=4, maxphase=4, target="global", cost=10, ap=2,
         desc="'Unforeseen' failures at your plants. City Treasury -35, +8 Unrest everywhere, the Old Guard "
              "starts to flee. +6 Heat. Requires Waterworks or Power Station."),
    dict(id="bond", name="Bond Swindle", phase=4, maxphase=4, target="global", cost=5, ap=1,
         desc="Sell the city a predatory refinancing deal. City Treasury -25, you pocket $15. +6 Heat."),
    dict(id="charter", name="New Charter", phase=4, maxphase=4, target="global", cost=0, ap=3,
         desc="Offer to bail out the bankrupt city if it dissolves the neighborhoods and hands all municipal "
              "authority to your syndicate. Requires Treasury below $0, 5+ council seats, 25+ Legitimacy."),
]
ACT = {a["id"]: a for a in ACTIONS}
ACTION_SFX = {"gala": "chime", "endow": "chime", "candidate": "coin", "calm": "calm", "buyprop": "coin",
              "rezone": "stamp", "tower": "tower", "discord": "discord", "shell": "shell", "pr": "typewriter",
              "newspaper": "press", "acquire": "acquire", "blackout": "blackout", "ratehike": "coin",
              "bribe": "bribe", "shortage": "shortage", "bond": "bond"}
SFX_VOL = {"alarm": 0.45, "shortage": 0.6, "telegraph": 0.55, "error": 0.7, "select": 0.5}

LENSES = [("normal", "City", TEXT), ("influence", "Influence", GOLD), ("cohesion", "Cohesion", TEAL),
          ("unrest", "Unrest", RED), ("property", "Property", GREEN)]


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
class District:
    def __init__(self, idx, d):
        (self.key, self.name, self.faction, self.seed, self.color, self.hrange,
         coh, pros, pop, self.flavor) = d
        self.idx = idx
        self.influence = START_INF[self.key]
        self.cohesion = coh
        self.base_coh = coh
        self.prosperity = pros
        self.unrest = 10
        self.pop = pop
        self.property = 0
        self.bought = False
        self.blackout = 0
        self.rezoned = 0
        self.towers = 0
        self.organized = False
        self.riot_flash = 0.0
        self.tiles, self.land, self.blds, self.segments = [], [], [], []
        self.neighbors = set()
        self.centroid = (0, 0)

    def seat_yours(self):
        return self.bought or self.influence >= 60


class Utility:
    def __init__(self, key, name, district, pref, cost, fee, desc):
        self.key, self.name, self.district, self.pref = key, name, district, pref
        self.cost, self.fee, self.desc = cost, fee, desc
        self.owned = False
        self.tile = pref


class CityMap:
    def __init__(self, districts, utils):
        rnd = random.Random(1958)
        self.districts = districts
        self.kind = [[None] * COLS for _ in range(ROWS)]
        self.owner = [[0] * COLS for _ in range(ROWS)]
        self.bld = {}
        self.util_at = {}
        self.water_tiles = []
        for r in range(ROWS):
            for c in range(COLS):
                rc = 15.2 + 1.8 * math.sin(c / 3.7)
                river = abs(r - rc) < 0.85
                bay = (c + (ROWS - 1 - r) * 1.3) < 3.2
                road = (c % 4 == 1) or (r % 4 == 2)
                if river or bay:
                    k = "bridge" if (river and c % 8 == 1) else "water"
                elif road:
                    k = "road"
                else:
                    k = "lot"
                self.kind[r][c] = k
                best, bd = 0, 1e9
                for i, d in enumerate(districts):
                    sc, sr = d.seed
                    dist = (math.hypot(c - sc, (r - sr) * 1.2)
                            + 1.1 * math.sin(c * 0.8 + i * 2.1) * math.cos(r * 0.6 + i * 1.7))
                    if dist < bd:
                        best, bd = i, dist
                self.owner[r][c] = best
        for r in range(ROWS):
            for c in range(COLS):
                d = districts[self.owner[r][c]]
                d.tiles.append((c, r))
                k = self.kind[r][c]
                if k == "water":
                    self.water_tiles.append((c, r))
                else:
                    d.land.append((c, r))
                if k == "lot":
                    park_p = {"gilded": 0.25, "collegium": 0.2}.get(d.key, 0.06)
                    if rnd.random() < park_p:
                        self.kind[r][c] = "park"
                        self.bld[(c, r)] = dict(seed=rnd.randrange(1 << 30))
                    else:
                        self.kind[r][c] = "bldg"
                        self.bld[(c, r)] = dict(h=rnd.randint(*d.hrange), inset=rnd.randint(2, 5),
                                                seed=rnd.randrange(1 << 30))
        # utilities
        for u in utils:
            di = [d.idx for d in districts if d.key == u.district][0]
            cands = [(c, r) for (c, r) in districts[di].land if self.kind[r][c] in ("bldg", "park")]
            cands.sort(key=lambda t: (t[0] - u.pref[0]) ** 2 + (t[1] - u.pref[1]) ** 2)
            u.tile = cands[0]
            c, r = u.tile
            self.kind[r][c] = "util"
            self.util_at[u.tile] = u
        for d in districts:
            d.blds = [t for t in d.land if self.kind[t[1]][t[0]] == "bldg"]
            rnd.shuffle(d.blds)
            xs = [c for c, r in d.land]
            ys = [r for c, r in d.land]
            # pick the land tile nearest the average as label anchor
            ax, ay = sum(xs) / len(xs), sum(ys) / len(ys)
            ct = min(d.land, key=lambda t: (t[0] - ax) ** 2 + (t[1] - ay) ** 2)
            d.centroid = (ct[0] * TILE + TILE // 2, ct[1] * TILE + TILE // 2)
        # adjacency & borders
        for r in range(ROWS):
            for c in range(COLS):
                o = self.owner[r][c]
                d = districts[o]
                for dc, dr in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                    nc, nr = c + dc, r + dr
                    x0, y0 = c * TILE, r * TILE
                    if dc == 1:
                        seg = ((x0 + TILE, y0), (x0 + TILE, y0 + TILE))
                    elif dc == -1:
                        seg = ((x0, y0), (x0, y0 + TILE))
                    elif dr == 1:
                        seg = ((x0, y0 + TILE), (x0 + TILE, y0 + TILE))
                    else:
                        seg = ((x0, y0), (x0 + TILE, y0))
                    if not (0 <= nc < COLS and 0 <= nr < ROWS):
                        d.segments.append(seg)
                        continue
                    o2 = self.owner[nr][nc]
                    if o2 != o:
                        d.segments.append(seg)
                        d.neighbors.add(o2)
        # roads list for traffic
        self.hroads = sorted({r for r in range(ROWS) if r % 4 == 2})
        self.vroads = sorted({c for c in range(COLS) if c % 4 == 1})
        self.chimneys = []

    def district_at(self, c, r):
        if 0 <= c < COLS and 0 <= r < ROWS:
            return self.districts[self.owner[r][c]]
        return None

    # ---------------------------------------------------------------- render
    def render(self, game):
        s = pygame.Surface((MAP_W, MAP_H))
        s.fill((16, 20, 28))
        self.chimneys = []
        self.beacons = []
        gold_sets, tower_sets = {}, {}
        for d in self.districts:
            n_gold = int(len(d.blds) * d.property / 100 * 0.75 + 0.5)
            gold_sets[d.idx] = set(d.blds[:n_gold])
            tower_sets[d.idx] = set(d.blds[len(d.blds) - d.towers:]) if d.towers else set()
        # ground
        for r in range(ROWS):
            for c in range(COLS):
                x, y = c * TILE, r * TILE
                k = self.kind[r][c]
                d = self.districts[self.owner[r][c]]
                rect = pygame.Rect(x, y, TILE, TILE)
                if k in ("water", "bridge"):
                    pygame.draw.rect(s, mix((14, 34, 64), (24, 60, 96), r / ROWS), rect)
                    if k == "bridge":
                        pygame.draw.rect(s, (52, 52, 60), (x + 6, y, TILE - 12, TILE))
                        pygame.draw.line(s, (120, 110, 90), (x + 6, y), (x + 6, y + TILE), 1)
                        pygame.draw.line(s, (120, 110, 90), (x + TILE - 7, y), (x + TILE - 7, y + TILE), 1)
                elif k == "road":
                    pygame.draw.rect(s, (36, 38, 48), rect)
                    hz, vt = r % 4 == 2, c % 4 == 1
                    if hz and not vt:
                        pygame.draw.line(s, (52, 54, 64), (x, y + 2), (x + TILE, y + 2))
                        pygame.draw.line(s, (52, 54, 64), (x, y + TILE - 3), (x + TILE, y + TILE - 3))
                        for dx in (3, 17):
                            pygame.draw.line(s, (120, 108, 60), (x + dx, y + TILE // 2), (x + dx + 7, y + TILE // 2))
                    elif vt and not hz:
                        pygame.draw.line(s, (52, 54, 64), (x + 2, y), (x + 2, y + TILE))
                        pygame.draw.line(s, (52, 54, 64), (x + TILE - 3, y), (x + TILE - 3, y + TILE))
                        for dy in (3, 17):
                            pygame.draw.line(s, (120, 108, 60), (x + TILE // 2, y + dy), (x + TILE // 2, y + dy + 7))
                    else:
                        for i in range(4, TILE - 4, 4):
                            pygame.draw.line(s, (70, 72, 82), (x + i, y + 1), (x + i, y + 4))
                elif k == "park":
                    pygame.draw.rect(s, mix((28, 58, 38), d.color, 0.08), rect)
                else:
                    pygame.draw.rect(s, mix((28, 30, 40), d.color, 0.14), rect)
        # shoreline glints
        for (c, r) in self.water_tiles:
            for dc, dr in ((0, -1), (0, 1)):
                nr = r + dr
                if 0 <= nr < ROWS and self.kind[nr][c] not in ("water", "bridge"):
                    yy = r * TILE + (0 if dr < 0 else TILE - 2)
                    pygame.draw.line(s, (60, 100, 130), (c * TILE, yy), (c * TILE + TILE, yy), 2)
        # objects in painter order
        for r in range(ROWS):
            for c in range(COLS):
                k = self.kind[r][c]
                d = self.districts[self.owner[r][c]]
                x, y = c * TILE, r * TILE
                if k == "bldg":
                    lit = 0.02 if d.blackout else 0.12 + d.prosperity / 220
                    self.draw_building(s, x, y, self.bld[(c, r)], d, (c, r) in gold_sets[d.idx],
                                       (c, r) in tower_sets[d.idx], lit)
                elif k == "park":
                    self.draw_park(s, x, y, self.bld[(c, r)])
                elif k == "util":
                    self.draw_util(s, x, y, self.util_at[(c, r)], d)
        # blackout veil
        veil = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        veil.fill((0, 0, 8, 150))
        for d in self.districts:
            if d.blackout:
                for (c, r) in d.tiles:
                    if self.kind[r][c] != "water":
                        s.blit(veil, (c * TILE, r * TILE))
        return s

    def draw_building(self, s, x, y, b, d, gold, tower, lit_p):
        rnd = random.Random(b["seed"])
        inset = b["inset"]
        w = TILE - inset * 2 - 3
        dx, dy = 4, 5
        h = 66 if tower else b["h"]
        fx = x + inset
        by = y + TILE - inset
        if tower:
            base = (56, 140, 165)
        else:
            base = mix((66, 70, 90), d.color, 0.32)
            if gold:
                base = mix(base, (196, 152, 58), 0.7)
        side = shade(base, 0.66)
        roof = shade(base, 1.3)
        front = pygame.Rect(fx, by - h, w, h)
        pygame.draw.polygon(s, side, [(fx + w, by), (fx + w, by - h), (fx + w + dx, by - h - dy), (fx + w + dx, by - dy)])
        pygame.draw.rect(s, base, front)
        pygame.draw.polygon(s, roof, [(fx, by - h), (fx + w, by - h), (fx + w + dx, by - h - dy), (fx + dx, by - h - dy)])
        if gold or tower:
            pygame.draw.line(s, (255, 214, 120), (fx, by - h), (fx + w, by - h), 1)
        warm = (255, 212, 128) if not tower else (190, 235, 255)
        dark = shade(base, 0.5)
        p = 0.75 if tower and lit_p > 0.05 else lit_p
        for wy in range(by - h + 3, by - 3, 5):
            for wx in range(fx + 2, fx + w - 2, 4):
                pygame.draw.rect(s, warm if rnd.random() < p else dark, (wx, wy, 2, 2))
        if tower:
            self.beacons.append((fx + w // 2 + 2, by - h - dy - 3))
        if d.key == "ironworks" and not gold and b["h"] > 14 and rnd.random() < 0.5:
            cx = fx + w - 4
            pygame.draw.rect(s, shade(base, 0.8), (cx, by - h - 12, 3, 12))
            self.chimneys.append((cx + 1, by - h - 13))

    def draw_park(self, s, x, y, b):
        rnd = random.Random(b["seed"])
        for _ in range(rnd.randint(2, 4)):
            tx, ty = x + rnd.randint(6, TILE - 6), y + rnd.randint(8, TILE - 4)
            rr = rnd.randint(3, 5)
            pygame.draw.circle(s, (20, 40, 26), (tx + 1, ty + 2), rr)
            pygame.draw.circle(s, (46, 96, 58), (tx, ty), rr)
            pygame.draw.circle(s, (70, 130, 80), (tx - 1, ty - 1), max(1, rr - 2))

    def draw_util(self, s, x, y, u, d):
        cx, cy = x + TILE // 2, y + TILE // 2
        g = (230, 190, 90)
        if u.owned:
            pygame.draw.circle(s, (90, 70, 20), (cx, cy), 17)
            pygame.draw.circle(s, g, (cx, cy), 17, 2)
        else:
            pygame.draw.circle(s, (40, 46, 60), (cx, cy), 17)
            pygame.draw.circle(s, (150, 160, 180), (cx, cy), 17, 1)
        if u.key == "water":
            for ox in (-6, 6):
                pygame.draw.ellipse(s, (70, 120, 170), (cx + ox - 6, cy - 6, 12, 14))
                pygame.draw.ellipse(s, (140, 200, 240), (cx + ox - 6, cy - 8, 12, 6))
        elif u.key == "power":
            pygame.draw.rect(s, (110, 100, 96), (cx - 10, cy - 2, 20, 10))
            for ox in (-6, 3):
                pygame.draw.rect(s, (150, 140, 130), (cx + ox, cy - 16, 4, 16))
                pygame.draw.rect(s, (220, 70, 60), (cx + ox, cy - 16, 4, 2))
                self.chimneys.append((x + TILE // 2 + ox + 2, y + TILE // 2 - 17))
        elif u.key == "transit":
            pygame.draw.rect(s, (150, 150, 170), (cx - 12, cy - 4, 24, 10))
            pygame.draw.arc(s, (210, 210, 230), (cx - 12, cy - 12, 24, 16), 0, math.pi, 3)
            pygame.draw.line(s, (90, 90, 100), (cx - 14, cy + 8), (cx + 14, cy + 8), 2)
        else:
            pygame.draw.rect(s, (120, 110, 80), (cx - 10, cy - 8, 20, 16))
            for i in range(-10, 10, 6):
                pygame.draw.line(s, (240, 150, 60), (cx + i, cy + 7), (cx + i + 4, cy - 7), 2)


# --------------------------------------------------------------------------
# Game
# --------------------------------------------------------------------------
class Game:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.districts = [District(i, d) for i, d in enumerate(DISTRICT_DEFS)]
        self.by = {d.key: d for d in self.districts}
        self.utils = [Utility(*u) for u in UTIL_DEFS]
        self.ubk = {u.key: u for u in self.utils}
        self.map = CityMap(self.districts, self.utils)
        self.turn = 0
        self.phase = 1
        self.cash = 70.0
        self.ap = AP_PER_TURN
        self.heat = 5.0
        self.legit = 50.0
        self.treasury = 120.0
        self.shells = 0
        self.newspaper = False
        self.log = []
        self.headline = f"THE {CITY.upper()} DAILY LEDGER: Council debates streetcar fares; Harbor Row fish fry draws record crowd."
        self.over = None
        self.coalition_warned = False
        self.modals = []
        self.floats = []
        self.dirty = True
        self.history = []
        self.last_income = 0
        self.record_history()
        self.update_organized()

    # ---------------------------------------------------------------- helpers
    def date(self, t=None):
        t = self.turn if t is None else t
        return f"Q{t % 4 + 1} {1958 + t // 4}"

    def say(self, msg, col=TEXT):
        self.log_total = getattr(self, "log_total", 0) + 1
        self.log.append((self.date(), msg, col))
        self.log = self.log[-60:]

    def float(self, target, msg, col=GOLD):
        if isinstance(target, District):
            x, y = target.centroid
        elif isinstance(target, Utility):
            x, y = target.tile[0] * TILE + TILE // 2, target.tile[1] * TILE
        else:
            x, y = MAP_W // 2, MAP_H // 2
        n = sum(1 for f in self.floats if abs(f[0] - x) < 30 and abs(f[1] - y) < 40)
        self.floats.append([x, y - 18 - n * 16, msg, col, 2.2])

    def add_heat(self, v):
        if v > 0:
            v *= (1 - 0.15 * self.shells)
        self.heat = clamp(self.heat + v)

    def seats(self):
        return sum(1 for d in self.districts if d.seat_yours())

    def utilities_owned(self):
        return sum(1 for u in self.utils if u.owned)

    def avg(self, attr):
        return sum(getattr(d, attr) for d in self.districts) / len(self.districts)

    def coalition(self):
        return sum(1 for d in self.districts if d.organized)

    def update_organized(self):
        for d in self.districts:
            d.organized = (d.cohesion >= 65 and d.unrest >= 35 and d.influence < 45
                           and d.blackout == 0 and not d.bought)

    def record_history(self):
        self.history.append((self.cash, self.treasury, self.avg("cohesion"), self.heat))

    def modal(self, title, body, col=GOLD):
        self.modals.append((title, body, col))

    # ---------------------------------------------------------------- actions
    def visible_actions(self):
        return [a for a in ACTIONS if a["phase"] <= self.phase <= a["maxphase"]]

    def cost(self, a, tgt):
        if a["id"] == "buyprop" and isinstance(tgt, District):
            c = 4 + tgt.prosperity // 8
            if tgt.rezoned:
                c = c // 2
            return max(2, int(c))
        if a["id"] == "acquire" and isinstance(tgt, Utility):
            return int(tgt.cost * (1 if self.seats() >= 4 else 1.5))
        return a["cost"]

    def requirement(self, a, tgt):
        if a["target"] == "district" and not isinstance(tgt, District):
            return "Select a district on the map"
        if a["target"] == "utility" and not isinstance(tgt, Utility):
            return "Select a utility on the map"
        f = getattr(self, "req_" + a["id"], None)
        if f:
            why = f(tgt)
            if why:
                return why
        if self.ap < a["ap"]:
            return "Not enough action points this quarter"
        if self.cash < self.cost(a, tgt):
            return f"Need ${self.cost(a, tgt)}M"
        return None

    def do(self, aid, tgt=None):
        a = ACT[aid]
        if self.over or self.requirement(a, tgt):
            return False
        self.cash -= self.cost(a, tgt)
        self.ap -= a["ap"]
        getattr(self, "act_" + aid)(tgt)
        self.update_organized()
        self.dirty = True
        self.check_end()
        return True

    # requirements
    def req_masterplan(self, _):
        if self.by["gilded"].influence < 50 or self.by["collegium"].influence < 50:
            return "Need 50+ Influence in Gilded Heights and Collegium"

    def req_buyprop(self, d):
        if d.property >= 100:
            return "You already own the whole district"

    def req_rezone(self, d):
        if d.influence < 35:
            return "Need 35+ Influence here"

    def req_tower(self, d):
        if d.property < 20:
            return "Need 20%+ Property here"
        if d.towers >= 3:
            return "No more room for towers"

    def req_shell(self, _):
        if self.shells >= 3:
            return "Already 3 shell companies"

    def req_pr(self, _):
        if self.by["collegium"].influence < 40:
            return "Need 40+ Influence in Collegium"

    def req_newspaper(self, _):
        if self.newspaper:
            return "You already own the Ledger"

    def req_emergency(self, _):
        if self.avg("cohesion") > 55:
            return f"Average Cohesion is {self.avg('cohesion'):.0f} (need 55 or less)"
        n = sum(1 for d in self.districts if d.property > 0)
        if n < 4:
            return f"Own Property in 4+ districts ({n}/4)"

    def req_acquire(self, u):
        if u.owned:
            return "You already own this"

    def req_blackout(self, d):
        if not self.ubk["power"].owned:
            return "Requires the Power Station"
        if d.blackout:
            return "Already dark"

    def req_ratehike(self, d):
        if not self.utilities_owned():
            return "Requires owning a utility"

    def req_bribe(self, d):
        if d.bought:
            return "Already on your payroll"

    def req_shortage(self, _):
        if not (self.ubk["power"].owned or self.ubk["water"].owned):
            return "Requires Waterworks or Power Station"

    def req_charter(self, _):
        if self.treasury >= 0:
            return f"Treasury still solvent (${self.treasury:.0f}M)"
        if self.seats() < 5:
            return f"Need 5 council seats ({self.seats()}/5)"
        if self.legit < 25:
            return "Need 25+ Legitimacy"

    # effects
    def act_gala(self, d):
        g = 14 if d.key == "gilded" else 8
        d.influence = clamp(d.influence + g)
        self.legit = clamp(self.legit + 3)
        self.float(d, f"+{g} Influence")
        self.say(f"Your gala in {d.name} is the talk of the season.", GOLD)

    def act_endow(self, d):
        g = 15 if d.key == "collegium" else 8
        d.influence = clamp(d.influence + g)
        d.cohesion = clamp(d.cohesion + 4)
        d.prosperity = clamp(d.prosperity + 2)
        self.legit = clamp(self.legit + 2)
        self.float(d, f"+{g} Influence")
        self.say(f"A new endowment bearing your name opens in {d.name}.", GOLD)

    def act_candidate(self, d):
        was = d.seat_yours()
        d.influence = clamp(d.influence + 12)
        self.add_heat(3)
        self.float(d, "+12 Influence")
        if d.seat_yours() and not was:
            self.say(f"Your candidate takes the {d.name} council seat.", GOLD)
            self.float(d, "SEAT WON", GOLD)
        else:
            self.say(f"Money flows quietly to a candidate in {d.name}.", DIM)

    def act_calm(self, d):
        d.unrest = clamp(d.unrest - 20)
        d.cohesion = clamp(d.cohesion + 3)
        self.legit = clamp(self.legit + 2)
        self.float(d, "-20 Unrest", TEAL)
        self.say(f"Mediators and repair crews calm the streets of {d.name}.", TEAL)

    def act_masterplan(self, _):
        self.legit = clamp(self.legit + 15)
        self.phase = 2
        self.say("The Ridgeport Modernization Plan is unveiled to applause.", GOLD)
        self.modal("PHASE II: THE ARCHITECT",
                   "The Master Plan is unveiled at the Collegium. The Old Guard calls you a visionary and the Faculty calls "
                   "it 'progress'.\n\nThe neighborhoods hold together because they look after themselves. Break that. "
                   "Buy property, rezone their streets, raise towers and set the districts against each other.\n\n"
                   "GOAL: bring average Cohesion down to 55 or less and own property in 4+ districts, "
                   "then declare Emergency Management.\n\nWATCH OUT: districts with high Cohesion and high Unrest "
                   "ORGANIZE. If 5 districts organize at once, a general strike recalls you from public life.")

    def act_buyprop(self, d):
        d.property = clamp(d.property + 10)
        d.prosperity = clamp(d.prosperity + 3)
        d.cohesion = clamp(d.cohesion - 5)
        d.unrest = clamp(d.unrest + 3)
        self.float(d, "+10% Property", GREEN)
        self.say(f"A holding company buys another block in {d.name}.", GREEN)

    def act_rezone(self, d):
        d.cohesion = clamp(d.cohesion - 12)
        d.unrest = clamp(d.unrest + 6)
        d.rezoned = 3
        self.add_heat(4)
        self.float(d, "-12 Cohesion", TEAL)
        self.say(f"New zoning lines carve {d.name} into 'redevelopment parcels'.", ORANGE)

    def act_tower(self, d):
        d.prosperity = clamp(d.prosperity + 15)
        d.cohesion = clamp(d.cohesion - 15)
        d.towers += 1
        self.legit = clamp(self.legit - 2)
        self.add_heat(3)
        moved = max(2, int(d.pop * 0.15))
        d.pop -= moved
        if d.neighbors:
            n = self.districts[self.rng.choice(sorted(d.neighbors))]
            n.pop += moved
            n.unrest = clamp(n.unrest + 12)
            n.prosperity = clamp(n.prosperity - 3)
            self.float(n, "+12 Unrest", RED)
            self.say(f"The Vane Tower rises in {d.name}; {moved}k displaced residents crowd into {n.name}.", ORANGE)
        self.float(d, "+15 Prosperity", GREEN)

    def act_discord(self, d):
        nb = sorted(d.neighbors) or [d.idx]
        n = self.districts[self.rng.choice(nb)]
        for x in {d, n}:
            x.cohesion = clamp(x.cohesion - 10)
            x.unrest = clamp(x.unrest + 6)
            self.float(x, "-10 Cohesion", TEAL)
        self.add_heat(4)
        rumors = [f"Ledger op-ed: '{d.name} taxes are paying for {n.name}'s new pavements.'",
                  f"Leaflets claim {n.name} landlords are behind {d.name}'s rent hikes.",
                  f"A 'leaked memo' says {n.name} will get the bus routes cut from {d.name}.",
                  f"Rumor: {n.name} union bosses cut a secret deal against {d.name}."]
        self.say(self.rng.choice(rumors), PURPLE)

    def act_shell(self, _):
        self.shells += 1
        self.heat = clamp(self.heat - 8)
        self.float(None, "-8 Heat", TEAL)
        names = ["Meridian Civic Holdings", "Northstar Renewal Trust", "Blue Lantern Partners"]
        self.say(f"{names[self.shells - 1]} is registered offshore.", DIM)

    def act_pr(self, _):
        self.legit = clamp(self.legit + 10)
        self.heat = clamp(self.heat - 5)
        self.float(self.by["collegium"], "+10 Legitimacy", GOLD)
        self.say("Faculty op-eds praise 'Efficiency through Partnership'.", GOLD)

    def act_newspaper(self, _):
        self.newspaper = True
        self.heat = clamp(self.heat - 15)
        self.float(self.by["midtown"], "-15 Heat", TEAL)
        self.say("You quietly acquire The Daily Ledger. The investigative desk is 'restructured'.", GOLD)

    def act_emergency(self, _):
        self.phase = 3
        self.legit = clamp(self.legit + 5)
        self.say("Council grants emergency powers to a 'Public-Private Renewal Board'. You chair it.", GOLD)
        self.modal("PHASE III: THE OWNER",
                   "With the districts squabbling, the council begs for 'expert management'. You are the expert.\n\n"
                   "Now take the city's arteries: the Waterworks, the Power Station, the Transit Hub and the "
                   "Sanitation Depot. Click a utility on the map to acquire it. Every one you own bills the city "
                   "Treasury every quarter.\n\nWith the Power Station you can order BLACKOUTS that break up protests.\n\n"
                   "GOAL: own 3 of the 4 utilities. Privatization is far cheaper with 4+ council seats.")

    def act_acquire(self, u):
        if self.seats() < 4:
            self.add_heat(15)
            self.say(f"Backroom deal: {u.name} is sold to your syndicate over loud objections.", ORANGE)
        else:
            self.say(f"Council votes to privatize the {u.name}. You are the only bidder.", GOLD)
        u.owned = True
        self.float(u, "ACQUIRED", GOLD)
        if self.phase == 3 and self.utilities_owned() >= 3:
            self.phase = 4
            self.modal("PHASE IV: THE SOVEREIGN",
                       "The city now runs on your water, your power, your trains and your trucks. It still has a "
                       "government, but not for long.\n\nManufacture the collapse. Engineer shortages, sell the city "
                       "predatory bonds and let the bills pile up until the Treasury goes into the red.\n\n"
                       "GOAL: with the Treasury below $0, 5+ council seats and 25+ Legitimacy, present your NEW CHARTER.\n\n"
                       "Careful: collapse breeds riots, and riots breed solidarity.")

    def act_blackout(self, d):
        d.blackout = 2
        d.unrest = clamp(d.unrest - 30)
        d.cohesion = clamp(d.cohesion - 10)
        d.prosperity = clamp(d.prosperity - 8)
        self.add_heat(8)
        self.legit = clamp(self.legit - 6)
        self.float(d, "BLACKOUT", (160, 170, 255))
        self.say(f"'Scheduled maintenance' plunges {d.name} into darkness. The rally is cancelled.", BLUE)

    def act_ratehike(self, d):
        gain = 3 + d.pop // 15 + self.utilities_owned() * 2
        self.cash += gain
        d.prosperity = clamp(d.prosperity - 5)
        d.unrest = clamp(d.unrest + 10)
        self.legit = clamp(self.legit - 2)
        self.float(d, f"+${gain}M", GREEN)
        self.say(f"Utility bills in {d.name} jump overnight.", ORANGE)

    def act_bribe(self, d):
        d.bought = True
        self.add_heat(14)
        self.float(d, "SEAT BOUGHT", GOLD)
        self.say(f"The councillor for {d.name} discovers a lucrative consulting contract.", PURPLE)

    def act_shortage(self, _):
        self.treasury -= 35
        for d in self.districts:
            d.unrest = clamp(d.unrest + 8)
        g = self.by["gilded"]
        g.prosperity = clamp(g.prosperity - 12)
        g.pop = max(10, g.pop - 5)
        self.by["collegium"].prosperity = clamp(self.by["collegium"].prosperity - 8)
        self.add_heat(6)
        self.float(None, "TREASURY -$35M", RED)
        self.say("Pumps fail, brownouts roll. City Hall pays emergency fees to your crews. Old families leave.", RED)

    def act_bond(self, _):
        self.treasury -= 25
        self.cash += 15
        self.add_heat(6)
        self.float(self.by["midtown"], "+$15M", GREEN)
        self.say("The city signs a 'restructuring' bond at ruinous interest. Your bank underwrites it.", PURPLE)

    def act_charter(self, _):
        self.over = ("win", "THE NEW CHARTER", self.victory_text())

    # ---------------------------------------------------------------- turn
    def end_turn(self):
        if self.over:
            return
        prop_inc = sum(d.property * d.prosperity / 250 for d in self.districts)
        tower_inc = sum(d.towers for d in self.districts) * 3
        fees = sum(u.fee for u in self.utils if u.owned)
        inc = 10 + prop_inc + tower_inc + fees
        self.cash += inc
        self.last_income = inc
        tax = sum(d.prosperity * d.pop for d in self.districts) / 500 * (1 - self.avg("unrest") / 250)
        riots = 0
        self.turn += 1
        for d in self.districts:
            d.cohesion = clamp(d.cohesion + (d.base_coh - d.cohesion) * 0.06)
            d.unrest = clamp(d.unrest - 2 + (2 if d.prosperity < 30 else 0))
            if not d.bought and d.influence > 0:
                d.influence = clamp(d.influence - (3 if d.unrest > 60 else 1))
            if d.bought and d.unrest >= 80 and self.rng.random() < 0.3:
                d.bought = False
                d.influence = clamp(d.influence - 15)
                self.say(f"Furious residents recall your bought councillor in {d.name}!", RED)
            d.blackout = max(0, d.blackout - 1)
            d.rezoned = max(0, d.rezoned - 1)
            if d.unrest >= 85 and self.rng.random() < 0.55:
                riots += 1
                d.prosperity = clamp(d.prosperity - 10)
                d.property = clamp(d.property - 5)
                d.cohesion = clamp(d.cohesion + 10)
                d.influence = clamp(d.influence - 10)
                d.unrest = clamp(d.unrest - 15)
                d.riot_flash = 4.0
                self.add_heat(4)
                self.legit = clamp(self.legit - 3)
                self.say(f"RIOT in {d.name}! Your properties burn and neighbors close ranks.", RED)
        self.treasury += tax - 64 - fees - riots * 8
        self.heat = clamp(self.heat - 2)
        if self.legit < 50:
            self.legit = clamp(self.legit + 1)
        # investigative press
        if self.heat > 50 and self.rng.random() < (0.12 if self.newspaper else 0.28):
            self.legit = clamp(self.legit - 8)
            self.add_heat(4)
            self.say("EXPOSÉ: reporters trace shell companies back to you. Legitimacy -8.", RED)
            self.headline = "STATE HOUSE CALLS FOR HEARINGS ON 'RENEWAL BOARD' CONTRACTS"
        elif self.rng.random() < 0.5:
            self.random_event()
        self.update_organized()
        n = self.coalition()
        if n >= 4 and not self.coalition_warned:
            self.coalition_warned = True
            self.modal("A PEOPLE'S COALITION FORMS",
                       f"{n} districts have organized against you, with block captains, union stewards and church "
                       "phone trees. If a fifth joins, they will call a general strike and recall your allies.\n\n"
                       "Break their cohesion, calm their streets, buy their councillors or cut their lights.", RED)
        elif n < 4:
            self.coalition_warned = False
        self.ap = AP_PER_TURN
        self.record_history()
        self.dirty = True
        self.check_end()

    def random_event(self):
        r = self.rng
        d = r.choice(self.districts)
        evs = [
            (lambda: (setattr(d, "cohesion", clamp(d.cohesion + 10)),
                      f"Street festival in {d.name} brings neighbors together. (+10 Cohesion)", TEAL)),
            (lambda: (self.add_heat(5), "City auditor requests contract records from the Renewal office. (+5 Heat)", ORANGE)),
            (lambda: (setattr(self, "cash", self.cash + 10), "Your shipping stocks rally. (+$10M)", GREEN)),
            (lambda: (setattr(self, "treasury", self.treasury + 20), "Federal highway grant lands in City Hall. (+$20M Treasury)", BLUE)),
            (lambda: (setattr(self, "treasury", self.treasury - 15), "Spring flooding along the river. (-$15M Treasury)", BLUE)),
            (lambda: ([setattr(x, "unrest", clamp(x.unrest + 8)) for x in (self.by["eastmarsh"], self.by["riverside"])],
                      "Heat wave: tempers flare in Eastmarsh and Riverside Flats. (+8 Unrest)", RED)[1:]),
            (lambda: ([setattr(x, "cohesion", clamp(x.cohesion + 6)) for x in [d] + [self.districts[i] for i in d.neighbors]],
                      f"A pastor in {d.name} organizes a cross-neighborhood supper. (+6 Cohesion nearby)", TEAL)[1:]),
            (lambda: (setattr(self.by["ironworks"], "cohesion", clamp(self.by["ironworks"].cohesion + 8)),
                      "The Steel Local holds a membership drive. (+8 Cohesion in Ironworks)", TEAL)),
            (lambda: (setattr(self, "legit", clamp(self.legit + 5)), "A magazine profile calls you 'the man who will save Ridgeport'. (+5 Legitimacy)", GOLD)),
            (lambda: (setattr(d, "prosperity", clamp(d.prosperity + 6)), f"A new factory order boosts {d.name}. (+6 Prosperity)", GREEN)),
            (lambda: (setattr(self.by["gilded"], "influence", clamp(self.by["gilded"].influence + 6)),
                      "A dowager of the Old Guard names you executor of her estate. (+6 Influence in Gilded Heights)", GOLD)),
            (lambda: (setattr(d, "unrest", clamp(d.unrest + 10)), f"A landlord dispute in {d.name} turns into a sit-in. (+10 Unrest)", RED)),
        ]
        res = r.choice(evs)()
        res = res[-2:]
        msg, col = res
        self.say(msg, col)
        self.headline = msg.split(" (")[0].upper()

    def check_end(self):
        if self.over:
            return
        if self.heat >= 100:
            self.over = ("lose", "INDICTED",
                         "A federal grand jury unseals forty-one counts of fraud, bribery and racketeering. Your shell "
                         "companies fold one by one, and the Ledger runs your mugshot above the fold.\n\n"
                         "Ridgeport's neighborhoods throw block parties the night of your arraignment.")
        elif self.legit <= 0:
            self.over = ("lose", "RUN OUT OF TOWN",
                         "Your name has become a curse word in every district. The Old Guard won't return your calls, "
                         "the Faculty denounces you, and the council strips you of every appointment.\n\n"
                         "You retire to a villa abroad. Nobody in Ridgeport misses you.")
        elif self.coalition() >= 5:
            self.over = ("lose", "GENERAL STRIKE",
                         "Dockers, steelworkers, parishioners, tenants and merchants walk out together. The city stops, "
                         "and your allies on the council fall in a recall election.\n\n"
                         "The neighborhoods you tried to divide discovered they had more in common with each other than with you.")
        elif self.turn >= MAX_TURNS:
            self.over = ("lose", "HISTORY MOVES ON",
                         "1968 arrives and the moment has passed. New money, new movements and new mayors fill the "
                         "vacuum. Your syndicate is a footnote: rich, influential, and not quite a king.")

    def victory_text(self):
        segs = ", ".join(f"{d.faction} are now 'Segment {chr(65 + i)}'" for i, d in enumerate(self.districts[:4]))
        return ("The bankrupt council meets by the light of your generators and passes the New Charter 5-4. "
                "Ridgeport's neighborhood boundaries are dissolved. Every municipal function now belongs to the "
                "Ridgeport Renewal Syndicate, and so does every vote that matters.\n\n"
                f"In your marketing department's new reports, {segs}.\n\n"
                "You own the water, the lights, the trains and the streets. Somewhere in Harbor Row, someone is "
                "already handing out leaflets.")


# --------------------------------------------------------------------------
# App / UI
# --------------------------------------------------------------------------
class App:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption("Urban Renewal: Ridgeport 1958")
        flags = pygame.SCALED | pygame.RESIZABLE
        try:
            self.screen = pygame.display.set_mode((W, H), flags)
        except pygame.error:
            self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.state = "title"
        self.t = 0.0
        self.game = None
        self.sel = None
        self.lens = 0
        self.base = None
        self.lens_cache = None
        self.overlay = pygame.Surface((MAP_W, MAP_H), pygame.SRCALPHA)
        self.particles = []
        self.cars = []
        self.buttons = []
        self.help_open = False
        self.ticker_x = 0.0
        self.last_hover_btn = None
        self.audio = Audio()
        self.make_title_art()

    # ---------------------------------------------------------------- title art
    def make_title_art(self):
        self.sky = pygame.Surface((W, H))
        for y in range(H):
            pygame.draw.line(self.sky, mix((8, 10, 28), (70, 36, 60), (y / H) ** 1.6), (0, y), (W, y))
        rnd = random.Random(7)
        self.stars = [(rnd.randrange(W), rnd.randrange(int(H * 0.6)), rnd.random() * 6.28) for _ in range(160)]

        def layer(color, win, hmin, hmax, seed, p):
            s = pygame.Surface((W * 2, 420), pygame.SRCALPHA)
            r = random.Random(seed)
            x = 0
            while x < W * 2:
                w = r.randint(34, 90)
                h = r.randint(hmin, hmax)
                pygame.draw.rect(s, color, (x, 420 - h, w, h))
                if r.random() < 0.25:
                    pygame.draw.line(s, color, (x + w // 2, 420 - h), (x + w // 2, 420 - h - r.randint(10, 40)), 2)
                for wy in range(420 - h + 8, 416, 10):
                    for wx in range(x + 5, x + w - 5, 8):
                        if r.random() < p:
                            pygame.draw.rect(s, win, (wx, wy, 3, 4))
                x += w + r.randint(0, 8)
            return s

        self.layers = [layer((26, 22, 44), (90, 80, 110), 120, 320, 1, 0.15),
                       layer((18, 16, 30), (200, 160, 100), 80, 250, 2, 0.22),
                       layer((8, 8, 14), (255, 210, 130), 40, 170, 3, 0.3)]

    # ---------------------------------------------------------------- loop
    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            self.t += dt
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                self.handle(e)
            self.audio.update(self.music_wanted(), dt)
            if self.state == "title":
                self.draw_title()
            else:
                self.update(dt)
                self.draw_game()
            pygame.display.flip()

    def new_game(self):
        self.game = Game()
        self.sel = None
        self.lens = 0
        self.particles = []
        self.init_cars()
        self.state = "play"
        self.game.modal(f"{CITY.upper()}, 1958",
                        "You are Augustus Vane, heir to a shipping fortune and a man of considerable intelligence and "
                        "fewer scruples.\n\nRidgeport is a city of proud neighborhoods: dockers and steelworkers, "
                        "parishes and merchant guilds, bohemians, professors and the Old Guard. Each one looks after "
                        "its own, which is exactly why nobody can control the whole.\n\nYou mean to change that. "
                        "You have ten years.\n\nPHASE I: THE ADVISOR. Become indispensable to the Old Guard (Gilded "
                        "Heights) and the Faculty (Collegium). Raise your Influence to 50 in both, then commission "
                        "the Master Plan.\n\nClick districts to select them. Press H for the full guide.")

    # ---------------------------------------------------------------- audio glue
    def sfx(self, name):
        self.audio.play(name, SFX_VOL.get(name, 1.0))

    def music_wanted(self):
        if self.state == "title" or not self.game:
            return "calm"
        if self.game.over:
            return None
        return "tense" if self.game.phase >= 3 else "calm"

    def clicked(self, cb):
        return lambda: (self.sfx("click"), cb())

    def perform(self, aid, tgt):
        g = self.game
        phase, seats = g.phase, g.seats()
        if not g.do(aid, tgt):
            self.sfx("error")
            return
        if g.over:
            self.sfx("win" if g.over[0] == "win" else "lose")
        elif g.phase != phase:
            self.sfx("phase")
        else:
            self.sfx(ACTION_SFX.get(aid, "click"))
            if g.seats() > seats:
                self.sfx("gavel")
        if aid == "blackout":
            self.audio.duck_music(2.0)

    def end_turn(self):
        g = self.game
        if g.over:
            return
        before, nmod = getattr(g, "log_total", 0), len(g.modals)
        g.end_turn()
        new = [m for _, m, _ in g.log[-min(len(g.log), g.log_total - before):]] if g.log_total > before else []
        self.sfx("turn")
        if g.over:
            self.sfx("win" if g.over[0] == "win" else "lose")
        elif any("RIOT" in m for m in new):
            self.sfx("riot")
        elif len(g.modals) > nmod or any("EXPOS" in m or "recall" in m for m in new):
            self.sfx("alarm")
        elif new:
            self.sfx("telegraph")

    def sound_toggles(self, x, y):
        """Draw the music / SFX toggle buttons and register them."""
        s = self.screen
        mx, my = pygame.mouse.get_pos()
        for i, (label, on, cb) in enumerate([("♪ Music", self.audio.music_on, self.audio.toggle_music),
                                             ("SFX", self.audio.sfx_on, self.audio.toggle_sfx)]):
            r = pygame.Rect(x, y + i * 23, 76, 20)
            hov = r.collidepoint(mx, my)
            pygame.draw.rect(s, (40, 36, 26) if on else (20, 22, 32), r, border_radius=5)
            pygame.draw.rect(s, GOLD if hov else (LINE if not on else (120, 100, 60)), r, 1, border_radius=5)
            text(s, f"{label} {'on' if on else 'off'}", r.center, 11, GOLD if on else DIM, True, "center")
            self.buttons.append((r, self.clicked(cb)))

    def init_cars(self):
        m = self.game.map
        rnd = random.Random(3)
        self.cars = []
        for _ in range(110):
            if rnd.random() < 0.5:
                r = rnd.choice(m.hroads)
                d = rnd.choice((-1, 1))
                self.cars.append([0, r * TILE + TILE // 2 + (4 if d > 0 else -4), rnd.uniform(0, MAP_W), d, rnd.uniform(25, 55)])
            else:
                c = rnd.choice(m.vroads)
                d = rnd.choice((-1, 1))
                self.cars.append([1, c * TILE + TILE // 2 + (-4 if d > 0 else 4), rnd.uniform(0, MAP_H), d, rnd.uniform(25, 55)])

    # ---------------------------------------------------------------- input
    def handle(self, e):
        if self.state == "title":
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.sfx("click")
                    self.new_game()
                elif e.key == pygame.K_m:
                    self.audio.toggle_music()
                elif e.key == pygame.K_n:
                    self.audio.toggle_sfx()
                elif e.key == pygame.K_h:
                    self.help_open = not self.help_open
                elif e.key == pygame.K_ESCAPE:
                    if self.help_open:
                        self.help_open = False
                    else:
                        pygame.quit()
                        sys.exit()
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if self.help_open:
                    self.help_open = False
                    return
                for rect, cb in self.buttons:
                    if rect.collidepoint(e.pos):
                        cb()
                        return
            return
        g = self.game
        if self.help_open:
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.help_open = False
            return
        if g.modals:
            if (e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE)) or \
                    (e.type == pygame.MOUSEBUTTONDOWN and e.button == 1):
                g.modals.pop(0)
                self.sfx("click")
            return
        if g.over:
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.sfx("click")
                self.new_game()
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                self.state = "title"
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for rect, cb in self.buttons:
                    if rect.collidepoint(e.pos):
                        cb()
                        return
            return
        if e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.end_turn()
            elif e.key == pygame.K_m:
                self.audio.toggle_music()
            elif e.key == pygame.K_n:
                self.audio.toggle_sfx()
            elif e.key == pygame.K_h:
                self.help_open = True
            elif e.key == pygame.K_ESCAPE:
                self.sel = None
            elif pygame.K_1 <= e.key <= pygame.K_5:
                self.lens = e.key - pygame.K_1
                self.lens_cache = None
                self.sfx("click")
            elif e.key == pygame.K_TAB:
                self.lens = (self.lens + 1) % len(LENSES)
                self.lens_cache = None
                self.sfx("click")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for rect, cb in self.buttons:
                if rect.collidepoint(e.pos):
                    cb()
                    return
            mx, my = e.pos
            if MAP_X <= mx < MAP_X + MAP_W and MAP_Y <= my < MAP_Y + MAP_H:
                c, r = (mx - MAP_X) // TILE, (my - MAP_Y) // TILE
                u = self.util_near(mx - MAP_X, my - MAP_Y)
                self.sel = u if u else g.map.district_at(c, r)
                self.sfx("select")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:
            self.sel = None

    def util_near(self, x, y):
        for u in self.game.utils:
            cx, cy = u.tile[0] * TILE + TILE // 2, u.tile[1] * TILE + TILE // 2
            if (x - cx) ** 2 + (y - cy) ** 2 <= 18 ** 2:
                return u
        return None

    # ---------------------------------------------------------------- update
    def update(self, dt):
        g = self.game
        if g.dirty:
            self.base = g.map.render(g)
            self.lens_cache = None
            g.dirty = False
        for f in g.floats:
            f[1] -= 18 * dt
            f[4] -= dt
        g.floats = [f for f in g.floats if f[4] > 0]
        for c in self.cars:
            c[2] += c[3] * c[4] * dt
            lim = MAP_W if c[0] == 0 else MAP_H
            if c[2] < -5:
                c[2] += lim + 10
            elif c[2] > lim + 5:
                c[2] -= lim + 10
        # smoke
        for (x, y) in g.map.chimneys:
            if random.random() < dt * 6:
                self.particles.append([x, y, random.uniform(-4, 4) + 6, random.uniform(-16, -10), 3.0, 3.0, (150, 150, 160)])
        for d in g.districts:
            if d.riot_flash > 0:
                d.riot_flash -= dt
                if random.random() < dt * 30:
                    x, y = d.centroid
                    self.particles.append([x + random.uniform(-30, 30), y + random.uniform(-20, 20),
                                           random.uniform(-5, 5), random.uniform(-30, -15), 1.2, 4.0, (255, 140, 40)])
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
            p[5] += dt * 2
        self.particles = [p for p in self.particles if p[4] > 0][-400:]
        self.ticker_x -= 70 * dt

    # ---------------------------------------------------------------- drawing: title
    def draw_title(self):
        s = self.screen
        s.blit(self.sky, (0, 0))
        for (x, y, ph) in self.stars:
            a = 0.5 + 0.5 * math.sin(self.t * 2 + ph)
            c = int(120 + 130 * a)
            s.set_at((x, y), (c, c, c))
        pygame.draw.circle(s, (240, 230, 200), (1200, 90), 40)
        pygame.draw.circle(s, mix((8, 10, 28), (70, 36, 60), 0.05), (1184, 80), 36)
        for i, ly in enumerate(self.layers):
            off = (self.t * (8 + i * 10)) % W
            s.blit(ly, (-off, H - 420))
            s.blit(ly, (-off + W * 2, H - 420))
        title_y = 150
        text(s, "URBAN RENEWAL", (W // 2, title_y), 84, GOLD, True, "center", shadow=True)
        text(s, f"{CITY}, 1958–1967  ·  A strategy game of money, power and a city that pushes back",
             (W // 2, title_y + 66), 18, (220, 200, 180), anchor="center", shadow=True)
        self.buttons = []
        hovered = None
        mx, my = pygame.mouse.get_pos()
        for i, (label, cb) in enumerate([("New Game", self.new_game),
                                         ("How to Play", lambda: setattr(self, "help_open", True)),
                                         ("Quit", lambda: (pygame.quit(), sys.exit()))]):
            r = pygame.Rect(W // 2 - 130, 300 + i * 66, 260, 50)
            hov = r.collidepoint(mx, my)
            box(s, r, (50, 40, 30) if hov else (24, 22, 34), GOLD if hov else LINE, 10)
            text(s, label, r.center, 22, GOLD if hov else TEXT, True, "center")
            self.buttons.append((r, self.clicked(cb)))
            if hov and self.last_hover_btn != label:
                self.audio.hover()
            if hov:
                hovered = label
        self.last_hover_btn = hovered
        self.sound_toggles(W - 92, 14)
        text(s, "Enter: start   ·   H: guide   ·   M: music   ·   N: sound   ·   Esc: quit", (W // 2, H - 24), 14, (200, 200, 215), anchor="center", shadow=True)
        if self.help_open:
            self.draw_help()

    # ---------------------------------------------------------------- drawing: game
    def draw_game(self):
        s = self.screen
        g = self.game
        s.fill(BG)
        self.buttons = []
        self.draw_topbar()
        self.draw_map()
        self.draw_panel()
        self.draw_log()
        self.draw_hover_tip()
        if g.over and not g.modals:
            self.draw_end()
        if g.modals:
            self.draw_modal(*g.modals[0])
        if self.help_open:
            self.draw_help()

    def draw_topbar(self):
        s, g = self.screen, self.game
        pygame.draw.rect(s, (16, 18, 30), (0, 0, W, 60))
        pygame.draw.line(s, LINE, (0, 60), (W, 60))
        text(s, "URBAN RENEWAL", (14, 8), 24, GOLD, True)
        ph, st = PHASES[g.phase]
        text(s, f"Phase {['I', 'II', 'III', 'IV'][g.phase - 1]}: {ph}", (15, 38), 12, DIM)
        x = 290

        def chip(label, val, col, w=118, barv=None, barcol=None):
            nonlocal x
            r = pygame.Rect(x, 8, w, 44)
            box(s, r, PANEL, LINE, 6)
            text(s, label, (x + 8, 12), 11, DIM)
            text(s, val, (x + 8, 26), 17, col, True)
            if barv is not None:
                bar(s, pygame.Rect(x + 8, 46, w - 16, 3), barv, barcol)
            x += w + 6

        chip("DATE", f"{g.date()}", TEXT, 96)
        chip("TURN", f"{g.turn + 1}/{MAX_TURNS}", TEXT, 80)
        chip("YOUR CASH", f"${g.cash:.0f}M", GREEN, 110)
        # AP
        r = pygame.Rect(x, 8, 96, 44)
        box(s, r, PANEL, LINE, 6)
        text(s, "ACTIONS", (x + 8, 12), 11, DIM)
        for i in range(AP_PER_TURN):
            pygame.draw.circle(s, GOLD if i < g.ap else (50, 56, 80), (x + 18 + i * 22, 36), 7)
        x += 102
        chip("HEAT", f"{g.heat:.0f}", RED if g.heat > 60 else ORANGE if g.heat > 35 else TEXT, 100, g.heat, RED)
        chip("LEGITIMACY", f"{g.legit:.0f}", GOLD if g.legit >= 25 else RED, 110, g.legit, GOLD)
        chip("CITY TREASURY", f"${g.treasury:.0f}M", BLUE if g.treasury >= 0 else RED, 126)
        chip("COUNCIL SEATS", f"{g.seats()}/9", GOLD if g.seats() >= 5 else TEXT, 116)
        n = g.coalition()
        chip("COALITION", f"{n}/5", RED if n >= 4 else ORANGE if n >= 2 else TEXT, 98)
        self.sound_toggles(W - 84, 8)

    def lens_surface(self):
        if self.lens_cache is not None:
            return self.lens_cache
        g = self.game
        key = LENSES[self.lens][0]
        surf = pygame.Surface((MAP_W, MAP_H), pygame.SRCALPHA)
        if key != "normal":
            col = LENSES[self.lens][2]
            for d in g.districts:
                v = getattr(d, key) / 100
                c = mix((30, 50, 110), col, v)
                tile = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
                tile.fill((*c, 150))
                for (tc, tr) in d.land:
                    surf.blit(tile, (tc * TILE, tr * TILE))
        self.lens_cache = surf
        return surf

    def draw_map(self):
        s, g = self.screen, self.game
        m = g.map
        s.blit(self.base, (MAP_X, MAP_Y))
        ov = self.overlay
        ov.fill((0, 0, 0, 0))
        # water shimmer
        for i, (c, r) in enumerate(m.water_tiles):
            ph = self.t * 1.5 + c * 0.7 + r * 1.3
            xo = int((math.sin(ph) * 0.5 + 0.5) * (TILE - 10))
            a = int(40 + 50 * (math.sin(ph * 1.7) * 0.5 + 0.5))
            pygame.draw.line(ov, (150, 200, 240, a), (c * TILE + xo, r * TILE + 8 + (i % 3) * 6),
                             (c * TILE + xo + 7, r * TILE + 8 + (i % 3) * 6))
        # cars
        for axis, fixed, pos, d, sp in self.cars:
            if axis == 0:
                x, y = pos, fixed
                tc, tr = int(x // TILE), int(y // TILE)
            else:
                x, y = fixed, pos
                tc, tr = int(x // TILE), int(y // TILE)
            if not (0 <= tc < COLS and 0 <= tr < ROWS):
                continue
            if m.kind[tr][tc] not in ("road", "bridge"):
                continue
            dist = g.districts[m.owner[tr][tc]]
            if dist.blackout and int(pos) % 3:
                continue
            if axis == 0:
                pygame.draw.rect(ov, (200, 200, 210, 230), (x - 3, y - 1, 6, 3))
                hx = x + 3 * d
                pygame.draw.circle(ov, (255, 240, 180, 160), (int(hx + 2 * d), int(y)), 2)
                pygame.draw.rect(ov, (255, 60, 60, 200), (int(x - 3 * d - (1 if d > 0 else 0)), int(y - 1), 1, 3))
            else:
                pygame.draw.rect(ov, (200, 200, 210, 230), (x - 1, y - 3, 3, 6))
                pygame.draw.circle(ov, (255, 240, 180, 160), (int(x), int(y + 5 * d)), 2)
        # particles
        for p in self.particles:
            a = int(clamp(p[4] / 3.0, 0, 1) * (200 if p[6][0] > 200 else 90))
            pygame.draw.circle(ov, (*p[6], a), (int(p[0]), int(p[1])), int(p[5]))
        # tower beacons
        blink = (math.sin(self.t * 4) > 0.2)
        for (bx, by) in getattr(m, "beacons", []):
            if blink:
                pygame.draw.circle(ov, (255, 70, 70, 220), (bx, by), 2)
                pygame.draw.circle(ov, (255, 70, 70, 60), (bx, by), 6)
        s.blit(ov, (MAP_X, MAP_Y))
        # lens
        if self.lens:
            s.blit(self.lens_surface(), (MAP_X, MAP_Y))
        # borders, hover/selection
        mx, my = pygame.mouse.get_pos()
        hov = None
        if MAP_X <= mx < MAP_X + MAP_W and MAP_Y <= my < MAP_Y + MAP_H and not g.modals and not g.over:
            hov = m.district_at((mx - MAP_X) // TILE, (my - MAP_Y) // TILE)
        self.hover_d = hov
        for d in g.districts:
            col = (90, 100, 130)
            w = 1
            if d is hov:
                col, w = (230, 235, 250), 2
            if d is self.sel:
                pulse = 0.6 + 0.4 * math.sin(self.t * 5)
                col, w = mix((120, 90, 30), GOLD, pulse), 3
            for (a, b) in d.segments:
                pygame.draw.line(s, col, (a[0] + MAP_X, a[1] + MAP_Y), (b[0] + MAP_X, b[1] + MAP_Y), w)
        if isinstance(self.sel, Utility):
            u = self.sel
            pygame.draw.circle(s, GOLD, (MAP_X + u.tile[0] * TILE + TILE // 2, MAP_Y + u.tile[1] * TILE + TILE // 2),
                               20 + int(2 * math.sin(self.t * 5)), 2)
        # labels and status markers
        lkey = LENSES[self.lens][0]
        for i, d in enumerate(g.districts):
            cx, cy = d.centroid[0] + MAP_X, d.centroid[1] + MAP_Y
            name = f"SEGMENT {chr(65 + i)}" if (g.over and g.over[0] == "win") else d.name.upper()
            text(s, name, (cx, cy - 6), 12, (245, 245, 250), True, "center", shadow=True)
            if lkey != "normal":
                text(s, f"{getattr(d, lkey):.0f}", (cx, cy + 12), 20, LENSES[self.lens][2], True, "center", shadow=True)
            else:
                tags = []
                if d.seat_yours():
                    tags.append(("SEAT", GOLD))
                if d.organized:
                    tags.append(("ORGANIZED", RED))
                if d.blackout:
                    tags.append(("DARK", (150, 160, 255)))
                tx = cx - sum(F(10, True).size(t)[0] + 10 for t, _ in tags) // 2
                for t, c in tags:
                    tw = F(10, True).size(t)[0] + 6
                    r = pygame.Rect(tx, cy + 4, tw, 14)
                    pygame.draw.rect(s, (10, 10, 16), r, border_radius=3)
                    pygame.draw.rect(s, c, r, 1, border_radius=3)
                    text(s, t, r.center, 10, c, True, "center")
                    tx += tw + 4
            if d.unrest >= 60:
                pr = 10 + 4 * math.sin(self.t * 6 + i)
                pygame.draw.circle(s, RED, (cx, cy - 26), int(pr), 2)
                text(s, "!", (cx, cy - 26), 14, RED, True, "center")
        # lens buttons
        lx = MAP_X + 8
        for i, (k, label, col) in enumerate(LENSES):
            tw = F(11, True).size(f"{i + 1} {label}")[0] + 14
            r = pygame.Rect(lx, MAP_Y + 8, tw, 22)
            on = self.lens == i
            pygame.draw.rect(s, (40, 36, 26) if on else (14, 16, 26), r, border_radius=5)
            pygame.draw.rect(s, col if on else LINE, r, 1, border_radius=5)
            text(s, f"{i + 1} {label}", r.center, 11, col if on else DIM, True, "center")
            self.buttons.append((r, self.clicked(lambda i=i: (setattr(self, "lens", i), setattr(self, "lens_cache", None)))))
            lx += tw + 4
        # floats
        for x, y, msg, col, life in g.floats:
            a = clamp(life / 0.6, 0, 1)
            img = F(14, True).render(msg, True, col)
            sh = F(14, True).render(msg, True, (0, 0, 0))
            img.set_alpha(int(255 * a))
            sh.set_alpha(int(200 * a))
            rr = img.get_rect(center=(x + MAP_X, y + MAP_Y))
            s.blit(sh, rr.move(1, 1))
            s.blit(img, rr)
        pygame.draw.rect(s, LINE, (MAP_X - 1, MAP_Y - 1, MAP_W + 2, MAP_H + 2), 1)

    def draw_panel(self):
        s, g = self.screen, self.game
        x0, w = PANEL_X, PANEL_W
        # objective
        r = pygame.Rect(x0, MAP_Y, w, 112)
        box(s, r, (26, 24, 20), (110, 90, 50))
        ph, _ = PHASES[g.phase]
        text(s, f"OBJECTIVE · {ph}", (x0 + 12, MAP_Y + 8), 12, GOLD, True)
        items = self.objectives()
        y = MAP_Y + 28
        for label, done in items:
            col = GREEN if done else TEXT
            pygame.draw.rect(s, col, (x0 + 14, y + 3, 10, 10), 0 if done else 1, border_radius=2)
            text(s, label, (x0 + 32, y), 13, col)
            y += 19
        # selection info
        y = MAP_Y + 120
        r = pygame.Rect(x0, y, w, 238)
        box(s, r)
        if isinstance(self.sel, District):
            self.draw_district_info(self.sel, x0 + 12, y + 8, w - 24)
        elif isinstance(self.sel, Utility):
            self.draw_util_info(self.sel, x0 + 12, y + 8, w - 24)
        else:
            self.draw_overview(x0 + 12, y + 8, w - 24)
        # actions
        y = MAP_Y + 366
        text(s, "ACTIONS", (x0 + 2, y), 12, DIM, True)
        y += 18
        acts = [a for a in g.visible_actions()]
        if not isinstance(self.sel, District):
            acts = [a for a in acts if a["target"] != "district"]
        if not isinstance(self.sel, Utility):
            acts = [a for a in acts if a["target"] != "utility"]
        acts.sort(key=lambda a: (a["target"] == "global", ACTIONS.index(a)))
        bw = (w - 6) // 2
        bh = 30
        mx, my = pygame.mouse.get_pos()
        self.hover_action = None
        for i, a in enumerate(acts):
            bx = x0 + (i % 2) * (bw + 6)
            by = y + (i // 2) * (bh + 4)
            rr = pygame.Rect(bx, by, bw, bh)
            why = g.requirement(a, self.sel)
            hov = rr.collidepoint(mx, my) and not g.modals and not g.over
            if hov:
                self.hover_action = (a, why)
            big = a["id"] in ("masterplan", "emergency", "charter")
            if why:
                box(s, rr, (22, 24, 34), (44, 48, 66), 6)
                nc, cc = (100, 106, 126), (80, 86, 104)
            else:
                box(s, rr, (60, 48, 26) if hov else (34, 40, 62) if not big else (52, 40, 22), GOLD if hov or big else LINE, 6)
                nc, cc = (TEXT if not big else GOLD), DIM
            text(s, a["name"], (bx + 9, by + 7), 13, nc, True)
            cost = g.cost(a, self.sel)
            ct = (f"${cost}" if cost else "free") + f" · {a['ap']}AP"
            text(s, ct, (bx + bw - 8, by + 9), 11, cc, anchor="topright")
            if not why:
                aid, tgt = a["id"], self.sel
                self.buttons.append((rr, lambda aid=aid, tgt=tgt: self.perform(aid, tgt)))
            else:
                self.buttons.append((rr, lambda: self.sfx("error")))
        if not isinstance(self.sel, District):
            ny = y + ((len(acts) + 1) // 2) * (bh + 4) + 6
            text(s, "Select a district for more actions.", (x0 + 4, ny), 12, DIM)
        # end turn
        r = pygame.Rect(x0, H - 62, w, 54)
        hov = r.collidepoint(mx, my) and not g.modals and not g.over
        box(s, r, (70, 50, 20) if hov else (46, 36, 20), GOLD, 10)
        text(s, "END QUARTER", (r.centerx, r.y + 10), 20, GOLD, True, "midtop")
        text(s, f"Space / Enter  ·  income last quarter ${g.last_income:.0f}M", (r.centerx, r.y + 35), 11, (200, 180, 140), anchor="midtop")
        self.buttons.append((r, self.end_turn))
        hb = self.hover_action[0]["id"] if self.hover_action else ("end" if hov else None)
        if hb and hb != self.last_hover_btn:
            self.audio.hover()
        self.last_hover_btn = hb

    def objectives(self):
        g = self.game
        if g.phase == 1:
            gi, co = g.by["gilded"].influence, g.by["collegium"].influence
            return [(f"Gilded Heights Influence ≥ 50   ({gi:.0f})", gi >= 50),
                    (f"Collegium Influence ≥ 50   ({co:.0f})", co >= 50),
                    ("Commission the Master Plan ($25M, 2 AP)", False),
                    ("Tip: galas work best in Gilded, endowments in Collegium", False)][:4]
        if g.phase == 2:
            ac = g.avg("cohesion")
            n = sum(1 for d in g.districts if d.property > 0)
            return [(f"Average Cohesion ≤ 55   ({ac:.0f})", ac <= 55),
                    (f"Own Property in 4+ districts   ({n}/4)", n >= 4),
                    ("Declare Emergency Management ($10M, 2 AP)", False),
                    ("Keep fewer than 5 districts organized", g.coalition() < 5)]
        if g.phase == 3:
            n = g.utilities_owned()
            return [(f"Own 3 of 4 utilities   ({n}/3)", n >= 3),
                    (f"4+ council seats for cheap privatization   ({g.seats()}/4)", g.seats() >= 4),
                    ("Click a utility icon on the map to select it", False),
                    ("Blackouts (Power Station) break up organizing", False)]
        return [(f"City Treasury below $0   (${g.treasury:.0f}M)", g.treasury < 0),
                (f"Hold 5 council seats   ({g.seats()}/5)", g.seats() >= 5),
                (f"Legitimacy ≥ 25   ({g.legit:.0f})", g.legit >= 25),
                ("Present the New Charter (3 AP)", False)]

    def draw_district_info(self, d, x, y, w):
        s = self.screen
        pygame.draw.rect(s, d.color, (x, y + 2, 6, 34), border_radius=2)
        text(s, d.name, (x + 14, y), 19, TEXT, True)
        text(s, f"{d.faction}  ·  pop {d.pop}k", (x + 14, y + 24), 12, DIM)
        seat = "BOUGHT" if d.bought else ("YOURS" if d.seat_yours() else "opposition")
        text(s, f"Council seat: {seat}", (x + w, y + 4), 12, GOLD if d.seat_yours() else DIM, anchor="topright")
        yy = text_block(s, d.flavor, x, y + 44, w, 12, (170, 176, 196), 3)
        yy += 4
        rows = [("Your Influence", d.influence, GOLD), ("Cohesion", d.cohesion, TEAL),
                ("Prosperity", d.prosperity, BLUE), ("Unrest", d.unrest, RED), ("Your Property", d.property, GREEN)]
        for label, v, col in rows:
            text(s, label, (x, yy), 12, DIM)
            bar(s, pygame.Rect(x + 110, yy + 3, w - 150, 9), v, col)
            text(s, f"{v:.0f}", (x + w, yy), 12, col, True, "topright")
            yy += 19
        tags = []
        if d.organized:
            tags.append(("ORGANIZED: high cohesion + unrest", RED))
        if d.blackout:
            tags.append((f"BLACKOUT ({d.blackout}q)", (150, 160, 255)))
        if d.rezoned:
            tags.append((f"REZONED: cheap land ({d.rezoned}q)", ORANGE))
        if d.towers:
            tags.append((f"{d.towers} luxury tower{'s' if d.towers > 1 else ''}", GREEN))
        tx = x
        for t, c in tags:
            tw = F(11, True).size(t)[0] + 10
            if tx + tw > x + w:
                tx = x
                yy += 18
            r = pygame.Rect(tx, yy + 2, tw, 16)
            pygame.draw.rect(s, c, r, 1, border_radius=4)
            text(s, t, r.center, 11, c, True, "center")
            tx += tw + 5

    def draw_util_info(self, u, x, y, w):
        s, g = self.screen, self.game
        text(s, u.name, (x, y), 19, GOLD if u.owned else TEXT, True)
        text(s, f"Located in {g.by[u.district].name}", (x, y + 24), 12, DIM)
        yy = text_block(s, u.desc, x, y + 48, w, 13, (190, 196, 214), 3)
        yy += 8
        text(s, f"Owner: {'YOUR SYNDICATE' if u.owned else 'City of ' + CITY}", (x, yy), 14, GOLD if u.owned else TEXT, True)
        yy += 22
        text(s, f"Purchase price: ${u.cost}M  (${int(u.cost * 1.5)}M without 4 seats)", (x, yy), 13, TEXT)
        yy += 20
        text(s, f"Service fee: ${u.fee}M / quarter, paid by the Treasury", (x, yy), 13, TEXT)
        yy += 24
        if g.phase < 3:
            text_block(s, "Utilities can only be privatized once you reach Phase III.", x, yy, w, 12, ORANGE)

    def draw_overview(self, x, y, w):
        s, g = self.screen, self.game
        text(s, "CITY OVERVIEW", (x, y), 12, DIM, True)
        text(s, "INF", (x + 170, y), 11, GOLD, True)
        text(s, "COH", (x + 215, y), 11, TEAL, True)
        text(s, "UNR", (x + 260, y), 11, RED, True)
        text(s, "PROP", (x + 305, y), 11, GREEN, True)
        text(s, "SEAT", (x + w, y), 11, DIM, True, "topright")
        yy = y + 18
        mx, my = pygame.mouse.get_pos()
        for d in g.districts:
            r = pygame.Rect(x - 4, yy - 1, w + 8, 22)
            if r.collidepoint(mx, my):
                pygame.draw.rect(s, PANEL2, r, border_radius=4)
            pygame.draw.rect(s, d.color, (x, yy + 4, 5, 12))
            text(s, d.name, (x + 12, yy + 2), 12, RED if d.organized else TEXT)
            text(s, f"{d.influence:.0f}", (x + 170, yy + 2), 12, GOLD)
            text(s, f"{d.cohesion:.0f}", (x + 215, yy + 2), 12, TEAL)
            text(s, f"{d.unrest:.0f}", (x + 260, yy + 2), 12, RED if d.unrest >= 60 else TEXT)
            text(s, f"{d.property:.0f}%", (x + 305, yy + 2), 12, GREEN)
            text(s, "●" if d.seat_yours() else "○", (x + w - 8, yy + 2), 12, GOLD if d.seat_yours() else DIM, anchor="topright")
            self.buttons.append((r, lambda d=d: (setattr(self, "sel", d), self.sfx("select"))))
            yy += 22
        text(s, "Red names are organized against you.", (x, yy + 2), 11, DIM)

    def draw_log(self):
        s, g = self.screen, self.game
        r = pygame.Rect(MAP_X, LOG_Y, MAP_W, LOG_H)
        box(s, r)
        y = LOG_Y + 8
        for date, msg, col in g.log[-4:]:
            text(s, date, (MAP_X + 10, y), 12, DIM)
            text(s, msg, (MAP_X + 76, y), 13, col)
            y += 19
        if not g.log:
            text(s, "Your story begins. Select a district on the map.", (MAP_X + 10, y), 13, DIM)
        # ticker
        tr = pygame.Rect(MAP_X + 1, LOG_Y + LOG_H - 26, MAP_W - 2, 25)
        pygame.draw.rect(s, (36, 16, 16), tr, border_bottom_left_radius=8, border_bottom_right_radius=8)
        lab = text(s, " THE DAILY LEDGER ", (tr.x + 6, tr.y + 5), 12, (255, 220, 200), True)
        clip = s.get_clip()
        area = pygame.Rect(lab.right + 8, tr.y, tr.right - lab.right - 12, tr.h)
        s.set_clip(area)
        msg = f"{g.headline}   ·   {g.date()}   ·   "
        mw = F(13, True).size(msg)[0]
        off = self.ticker_x % mw
        xx = area.x - off
        while xx < area.right:
            text(s, msg, (xx, tr.y + 5), 13, (240, 200, 180), True)
            xx += mw
        s.set_clip(clip)

    def draw_hover_tip(self):
        s, g = self.screen, self.game
        if g.modals or g.over or self.help_open:
            return
        mx, my = pygame.mouse.get_pos()
        lines = None
        if getattr(self, "hover_action", None):
            a, why = self.hover_action
            body = a["desc"]
            lines = (a["name"], body, why)
        elif MAP_X <= mx < MAP_X + MAP_W and MAP_Y <= my < MAP_Y + MAP_H:
            u = self.util_near(mx - MAP_X, my - MAP_Y)
            if u:
                lines = (u.name, f"{'Owned by you' if u.owned else 'City-owned'} · ${u.cost}M · fee ${u.fee}M/q", None)
            elif self.hover_d:
                d = self.hover_d
                lines = (f"{d.name}: {d.faction}",
                         f"Influence {d.influence:.0f} · Cohesion {d.cohesion:.0f} · Unrest {d.unrest:.0f} · Property {d.property:.0f}%",
                         None)
        if not lines:
            return
        title, body, why = lines
        tw = 330
        bl = wrap(body, 12, tw - 20)
        h = 30 + len(bl) * 16 + (20 if why else 0)
        x = mx - tw - 14 if mx > W / 2 else mx + 16
        y = min(my + 14, H - h - 6)
        r = pygame.Rect(x, y, tw, h)
        box(s, r, (14, 16, 26), GOLD, 6)
        text(s, title, (x + 10, y + 7), 13, GOLD, True)
        yy = y + 27
        for ln in bl:
            text(s, ln, (x + 10, yy), 12, TEXT)
            yy += 16
        if why:
            text(s, "✕ " + why, (x + 10, yy + 2), 12, RED, True)

    def draw_modal(self, title, body, col):
        s = self.screen
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 170))
        s.blit(veil, (0, 0))
        mw = 660
        lines = wrap(body, 15, mw - 60)
        mh = 110 + len(lines) * 21 + 50
        r = pygame.Rect((W - mw) // 2, (H - mh) // 2, mw, mh)
        box(s, r, (18, 18, 28), col, 12)
        pygame.draw.rect(s, col, (r.x, r.y, mw, 5), border_top_left_radius=12, border_top_right_radius=12)
        text(s, title, (r.centerx, r.y + 26), 26, col, True, "midtop")
        y = r.y + 78
        for ln in lines:
            text(s, ln, (r.x + 30, y), 15, TEXT)
            y += 21
        text(s, "Click or press Enter to continue", (r.centerx, r.bottom - 32), 12, DIM, anchor="midtop")

    def draw_end(self):
        s, g = self.screen, self.game
        kind, title, body = g.over
        col = GOLD if kind == "win" else RED
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 185))
        s.blit(veil, (0, 0))
        mw, mh = 760, 600
        r = pygame.Rect((W - mw) // 2, (H - mh) // 2, mw, mh)
        box(s, r, (16, 16, 24), col, 14)
        text(s, "VICTORY" if kind == "win" else "DEFEAT", (r.centerx, r.y + 18), 14, DIM, True, "midtop")
        text(s, title, (r.centerx, r.y + 38), 40, col, True, "midtop")
        y = text_block(s, body, r.x + 36, r.y + 100, mw - 72, 15, TEXT, 6)
        # chart of history
        cr = pygame.Rect(r.x + 36, y + 14, mw - 72, 150)
        box(s, cr, (22, 24, 36), LINE, 6)
        hist = g.history
        series = [(0, "Your cash", GREEN), (1, "City treasury", BLUE), (2, "Avg cohesion", TEAL), (3, "Heat", RED)]
        allv = [h[i] for h in hist for i in (0, 1)]
        lo, hi = min(min(allv), 0), max(max(allv), 100)
        for idx, label, c in series:
            pts = []
            for k, h in enumerate(hist):
                px = cr.x + 10 + (cr.w - 20) * (k / max(1, len(hist) - 1))
                v = h[idx]
                py = cr.bottom - 10 - (cr.h - 20) * ((v - lo) / (hi - lo))
                pts.append((px, py))
            if len(pts) > 1:
                pygame.draw.lines(s, c, False, pts, 2)
        zy = cr.bottom - 10 - (cr.h - 20) * ((0 - lo) / (hi - lo))
        pygame.draw.line(s, (80, 80, 100), (cr.x + 6, zy), (cr.right - 6, zy), 1)
        lx = cr.x + 10
        for _, label, c in series:
            pygame.draw.rect(s, c, (lx, cr.y + 8, 10, 10))
            lx = text(s, label, (lx + 14, cr.y + 5), 12, c).right + 14
        st = (f"Quarters played: {g.turn}   ·   Seats: {g.seats()}/9   ·   Utilities: {g.utilities_owned()}/4   ·   "
              f"Fortune: ${g.cash:.0f}M")
        text(s, st, (r.centerx, cr.bottom + 12), 13, DIM, anchor="midtop")
        mx, my = pygame.mouse.get_pos()
        for i, (label, cb) in enumerate([("Play Again", self.clicked(self.new_game)),
                                         ("Title Screen", self.clicked(lambda: setattr(self, "state", "title")))]):
            br = pygame.Rect(r.centerx - 210 + i * 220, r.bottom - 64, 200, 44)
            hov = br.collidepoint(mx, my)
            box(s, br, (60, 46, 24) if hov else (30, 30, 44), col, 10)
            text(s, label, br.center, 17, col if hov else TEXT, True, "center")
            self.buttons.append((br, cb))

    def draw_help(self):
        s = self.screen
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 210))
        s.blit(veil, (0, 0))
        r = pygame.Rect(90, 50, W - 180, H - 100)
        box(s, r, (16, 18, 28), GOLD, 12)
        text(s, "HOW TO PLAY", (r.centerx, r.y + 16), 28, GOLD, True, "midtop")
        cols = [
            ("THE GOAL",
             "You have 40 quarters (1958-1967) to turn Ridgeport into your private company. Climb four phases: "
             "Advisor, Architect, Owner, Sovereign. Then present the New Charter.\n\n"
             "PHASE I: Win 50 Influence with the Old Guard and the Faculty, then commission the Master Plan.\n"
             "PHASE II: Lower average Cohesion to 55 or less and buy property in 4 districts, then declare Emergency Management.\n"
             "PHASE III: Privatize 3 of the 4 utilities.\n"
             "PHASE IV: Drive the Treasury below $0, hold 5 council seats, keep Legitimacy at 25+, and present the Charter."),
            ("THE CITY",
             "INFLUENCE: your sway in a district. At 60+ its council seat votes with you. It decays each quarter.\n"
             "COHESION: how tightly a community sticks together. It slowly recovers toward its natural level.\n"
             "UNREST: anger. At 85+ riots can break out, which burn your property and unite the district.\n"
             "PROSPERITY: drives taxes and your property income.\n\n"
             "ORGANIZED: a district with Cohesion 65+, Unrest 35+ and your Influence under 45 organizes against you. "
             "Five at once means a general strike and you lose."),
            ("YOU",
             "CASH: you earn $10M base each quarter, plus property, towers and utility fees.\n"
             "ACTIONS: 3 per quarter.\n"
             "HEAT: scrutiny from prosecutors. Above 50, journalists may publish exposés. At 100 you are indicted. "
             "Shell companies and owning the newspaper help.\n"
             "LEGITIMACY: your public image. At 0 you are run out of town.\n\n"
             "CONTROLS: click to select · 1-5 or Tab: map lenses · Space: end quarter · Esc: deselect · H: this guide · "
             "M: music on/off · N: sound effects on/off"),
        ]
        cw = (r.w - 80) // 3
        for i, (h, b) in enumerate(cols):
            x = r.x + 24 + i * (cw + 16)
            text(s, h, (x, r.y + 70), 16, GOLD, True)
            text_block(s, b, x, r.y + 96, cw, 13, TEXT, 5)
        text(s, "Click or press any key to close", (r.centerx, r.bottom - 30), 12, DIM, anchor="midtop")


if __name__ == "__main__":
    App().run()
