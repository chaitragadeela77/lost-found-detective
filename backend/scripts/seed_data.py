"""Seed dataset of 30 realistic campus items (15 lost, 15 found) including look-alikes."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class SeedItem:
    key: str
    owner_id: str
    kind: Literal["lost", "found"]
    category: str
    title: str
    description: str
    colour: str
    brand: str
    place_name: str
    lat: float
    lng: float
    occurred_from: str
    occurred_to: str | None
    secret_details: str
    pair_key: str | None  # Ground-truth counterpart key for evaluation


SEED_ITEMS: list[SeedItem] = [
    # --- Pair 1: Navy Hydro Flask (Main Library) ---
    SeedItem(
        key="L1", owner_id="u1", kind="lost", category="bottles",
        title="Navy Hydro Flask 32oz bottle",
        description="Matte navy insulated bottle with black straw lid",
        colour="Navy", brand="Hydro Flask", place_name="Main Library",
        lat=37.4266, lng=-122.1670,
        occurred_from="2026-12-20T13:00:00+00:00", occurred_to="2026-12-20T15:00:00+00:00",
        secret_details="Small dent on bottom rim", pair_key="F1",
    ),
    SeedItem(
        key="F1", owner_id="u2", kind="found", category="bottles",
        title="Navy blue Hydro Flask water bottle",
        description="Insulated navy bottle with black straw cap left on 2nd floor desk",
        colour="Navy", brand="Hydro Flask", place_name="Main Library",
        lat=37.4267, lng=-122.1671,
        occurred_from="2026-12-20T15:30:00+00:00", occurred_to=None,
        secret_details="Dent near bottom", pair_key="L1",
    ),
    # --- Look-alike for Pair 1: Different colour & location ---
    SeedItem(
        key="L2", owner_id="u3", kind="lost", category="bottles",
        title="Black Hydro Flask 24oz",
        description="Black metal bottle with loop cap",
        colour="Black", brand="Hydro Flask", place_name="Athletics Center",
        lat=37.4315, lng=-122.1628,
        occurred_from="2026-12-20T10:00:00+00:00", occurred_to="2026-12-20T11:30:00+00:00",
        secret_details="Initials KM on cap", pair_key="F2",
    ),
    SeedItem(
        key="F2", owner_id="u4", kind="found", category="bottles",
        title="Black Hydro Flask bottle",
        description="24oz black bottle near weight room bench",
        colour="Black", brand="Hydro Flask", place_name="Athletics Center",
        lat=37.4316, lng=-122.1629,
        occurred_from="2026-12-20T11:45:00+00:00", occurred_to=None,
        secret_details="KM written on lid", pair_key="L2",
    ),
    # --- Pair 3: Sony Earbuds (Student Union) ---
    SeedItem(
        key="L3", owner_id="u5", kind="lost", category="electronics",
        title="Black Sony WF-1000XM5 earbuds case",
        description="Matte black charging case with USB-C port",
        colour="Black", brand="Sony", place_name="Student Union",
        lat=37.4241, lng=-122.1705,
        occurred_from="2026-12-21T12:00:00+00:00", occurred_to="2026-12-21T13:30:00+00:00",
        secret_details="Right bud missing foam tip", pair_key="F3",
    ),
    SeedItem(
        key="F3", owner_id="u6", kind="found", category="electronics",
        title="Black Sony wireless earbuds case",
        description="Small matte black Sony charging case found by coffee counter",
        colour="Black", brand="Sony", place_name="Student Union",
        lat=37.4242, lng=-122.1704,
        occurred_from="2026-12-21T13:45:00+00:00", occurred_to=None,
        secret_details="Right earbud has no foam tip", pair_key="L3",
    ),
    # --- Look-alike for Pair 3: White Apple AirPods (Engineering Quad) ---
    SeedItem(
        key="L4", owner_id="u7", kind="lost", category="electronics",
        title="White AirPods Pro case",
        description="White Apple charging case in clear silicone sleeve",
        colour="White", brand="Apple", place_name="Engineering Quad",
        lat=37.4282, lng=-122.1742,
        occurred_from="2026-12-21T09:00:00+00:00", occurred_to="2026-12-21T11:00:00+00:00",
        secret_details="Name engraved inside lid", pair_key="F4",
    ),
    SeedItem(
        key="F4", owner_id="u8", kind="found", category="electronics",
        title="Apple AirPods Pro white case",
        description="White AirPods case with clear cover on lecture hall seat",
        colour="White", brand="Apple", place_name="Engineering Quad",
        lat=37.4283, lng=-122.1741,
        occurred_from="2026-12-21T11:15:00+00:00", occurred_to=None,
        secret_details="Engraved text inside", pair_key="L4",
    ),
    # --- Pair 5: MacBook Charger (Science Hall) ---
    SeedItem(
        key="L5", owner_id="u9", kind="lost", category="electronics",
        title="Apple 67W USB-C MacBook charger",
        description="White Apple power brick with braided USB-C cable",
        colour="White", brand="Apple", place_name="Science Hall",
        lat=37.4295, lng=-122.1684,
        occurred_from="2026-12-22T14:00:00+00:00", occurred_to="2026-12-22T16:00:00+00:00",
        secret_details="Blue electrical tape near plug", pair_key="F5",
    ),
    SeedItem(
        key="F5", owner_id="u10", kind="found", category="electronics",
        title="White Apple USB-C laptop charger",
        description="67W Apple power adapter with braided cord left at lab bench",
        colour="White", brand="Apple", place_name="Science Hall",
        lat=37.4294, lng=-122.1685,
        occurred_from="2026-12-22T16:10:00+00:00", occurred_to=None,
        secret_details="Blue tape wrap", pair_key="L5",
    ),
    # --- Pair 6: Grey Patagonia Backpack (Dining Commons) ---
    SeedItem(
        key="L6", owner_id="u11", kind="lost", category="bags",
        title="Grey Patagonia Refugio backpack",
        description="26L grey daypack with orange zipper pulls",
        colour="Grey", brand="Patagonia", place_name="Dining Commons",
        lat=37.4252, lng=-122.1731,
        occurred_from="2026-12-22T18:00:00+00:00", occurred_to="2026-12-22T19:00:00+00:00",
        secret_details="Chemistry textbook inside", pair_key="F6",
    ),
    SeedItem(
        key="F6", owner_id="u12", kind="found", category="bags",
        title="Grey Patagonia backpack",
        description="Grey daypack with orange zip pulls near salad bar",
        colour="Grey", brand="Patagonia", place_name="Dining Commons",
        lat=37.4253, lng=-122.1730,
        occurred_from="2026-12-22T19:15:00+00:00", occurred_to=None,
        secret_details="Organic chem book inside", pair_key="L6",
    ),
    # --- Look-alike for Pair 6: Black North Face Backpack ---
    SeedItem(
        key="L7", owner_id="u13", kind="lost", category="bags",
        title="Black North Face Borealis backpack",
        description="Black nylon backpack with bungee cords on front",
        colour="Black", brand="The North Face", place_name="Main Library",
        lat=37.4266, lng=-122.1670,
        occurred_from="2026-12-23T11:00:00+00:00", occurred_to="2026-12-23T12:30:00+00:00",
        secret_details="Red calculator in front pocket", pair_key="F7",
    ),
    SeedItem(
        key="F7", owner_id="u14", kind="found", category="bags",
        title="Black North Face backpack",
        description="Black Borealis pack with front bungee cords at library café",
        colour="Black", brand="The North Face", place_name="Main Library",
        lat=37.4265, lng=-122.1672,
        occurred_from="2026-12-23T12:45:00+00:00", occurred_to=None,
        secret_details="Graphing calculator inside", pair_key="L7",
    ),
    # --- Pair 8: Dorm Key + Blue Lanyard ---
    SeedItem(
        key="L8", owner_id="u15", kind="lost", category="keys",
        title="Dorm key on blue lanyard",
        description="Brass key and keycard on royal blue campus lanyard",
        colour="Blue", brand="", place_name="Engineering Quad",
        lat=37.4282, lng=-122.1742,
        occurred_from="2026-12-23T15:00:00+00:00", occurred_to="2026-12-23T16:30:00+00:00",
        secret_details="Key stamped 408B", pair_key="F8",
    ),
    SeedItem(
        key="F8", owner_id="u16", kind="found", category="keys",
        title="Blue lanyard with brass key",
        description="Royal blue campus lanyard with dorm key outside auditorium",
        colour="Blue", brand="", place_name="Engineering Quad",
        lat=37.4281, lng=-122.1743,
        occurred_from="2026-12-23T16:40:00+00:00", occurred_to=None,
        secret_details="408B on key", pair_key="L8",
    ),
    # --- Look-alike for Pair 8: Red Lanyard Keys (different place/colour) ---
    SeedItem(
        key="L9", owner_id="u17", kind="lost", category="keys",
        title="Car key fob on red lanyard",
        description="Honda key fob with red fabric lanyard",
        colour="Red", brand="Honda", place_name="Athletics Center",
        lat=37.4315, lng=-122.1628,
        occurred_from="2026-12-24T08:00:00+00:00", occurred_to="2026-12-24T09:30:00+00:00",
        secret_details="Mini brass carabiner", pair_key="F9",
    ),
    SeedItem(
        key="F9", owner_id="u18", kind="found", category="keys",
        title="Honda car key with red lanyard",
        description="Black Honda fob attached to red lanyard near bleachers",
        colour="Red", brand="Honda", place_name="Athletics Center",
        lat=37.4314, lng=-122.1627,
        occurred_from="2026-12-24T09:45:00+00:00", occurred_to=None,
        secret_details="Small brass clip", pair_key="L9",
    ),
    # --- Pair 10: Brown Leather Wallet ---
    SeedItem(
        key="L10", owner_id="u19", kind="lost", category="id_wallet",
        title="Brown leather bifold wallet",
        description="Worn brown leather wallet",
        colour="Brown", brand="Fossil", place_name="Student Union",
        lat=37.4241, lng=-122.1705,
        occurred_from="2026-12-24T12:00:00+00:00", occurred_to="2026-12-24T13:00:00+00:00",
        secret_details="Student ID ends in 4412", pair_key="F10",
    ),
    SeedItem(
        key="F10", owner_id="u20", kind="found", category="id_wallet",
        title="Fossil brown leather wallet",
        description="Brown leather bifold wallet found on patio bench",
        colour="Brown", brand="Fossil", place_name="Student Union",
        lat=37.4240, lng=-122.1706,
        occurred_from="2026-12-24T13:15:00+00:00", occurred_to=None,
        secret_details="ID ending 4412 inside", pair_key="L10",
    ),
    # --- Unmatched items & extra look-alikes (5 lost + 5 found) ---
    SeedItem(
        key="L11", owner_id="u21", kind="lost", category="clothing",
        title="Green Patagonia fleece jacket",
        description="Forest green zip-up fleece medium",
        colour="Green", brand="Patagonia", place_name="Dining Commons",
        lat=37.4252, lng=-122.1731,
        occurred_from="2026-12-24T17:00:00+00:00", occurred_to="2026-12-24T18:00:00+00:00",
        secret_details="Receipt in left pocket", pair_key=None,
    ),
    SeedItem(
        key="F11", owner_id="u22", kind="found", category="clothing",
        title="Black Nike hoodie",
        description="Black pullover sweatshirt size L",
        colour="Black", brand="Nike", place_name="Athletics Center",
        lat=37.4315, lng=-122.1628,
        occurred_from="2026-12-24T18:30:00+00:00", occurred_to=None,
        secret_details="Small paint stain on sleeve", pair_key=None,
    ),
    SeedItem(
        key="L12", owner_id="u23", kind="lost", category="books",
        title="Linear Algebra textbook",
        description="Hardcover Gilbert Strang 5th edition",
        colour="Blue", brand="", place_name="Science Hall",
        lat=37.4295, lng=-122.1684,
        occurred_from="2026-12-19T14:00:00+00:00", occurred_to="2026-12-19T15:00:00+00:00",
        secret_details="Sticky note on chapter 4", pair_key=None,
    ),
    SeedItem(
        key="F12", owner_id="u24", kind="found", category="books",
        title="Spiral physics notebook",
        description="Red Five Star spiral notebook",
        colour="Red", brand="Five Star", place_name="Main Library",
        lat=37.4266, lng=-122.1670,
        occurred_from="2026-12-19T16:00:00+00:00", occurred_to=None,
        secret_details="Name on inside cover", pair_key=None,
    ),
    SeedItem(
        key="L13", owner_id="u25", kind="lost", category="electronics",
        title="Ti-84 Plus CE calculator",
        description="Black graphing calculator with slide cover",
        colour="Black", brand="Texas Instruments", place_name="Engineering Quad",
        lat=37.4282, lng=-122.1742,
        occurred_from="2026-12-18T09:00:00+00:00", occurred_to="2026-12-18T11:00:00+00:00",
        secret_details="Yellow sticker on back", pair_key=None,
    ),
    SeedItem(
        key="F13", owner_id="u26", kind="found", category="electronics",
        title="Silver iPad Pencil",
        description="White/silver Apple Pencil 2nd gen",
        colour="White", brand="Apple", place_name="Science Hall",
        lat=37.4295, lng=-122.1684,
        occurred_from="2026-12-18T12:00:00+00:00", occurred_to=None,
        secret_details="Tiny nick near tip", pair_key=None,
    ),
    SeedItem(
        key="L14", owner_id="u27", kind="lost", category="id_wallet",
        title="Black cardholder wallet",
        description="Slim black leather cardholder",
        colour="Black", brand="Herschel", place_name="Dining Commons",
        lat=37.4252, lng=-122.1731,
        occurred_from="2026-12-17T18:00:00+00:00", occurred_to="2026-12-17T19:00:00+00:00",
        secret_details="Transit pass inside", pair_key=None,
    ),
    SeedItem(
        key="F14", owner_id="u28", kind="found", category="bottles",
        title="Green Yeti Rambler mug",
        description="Olive green insulated travel mug",
        colour="Green", brand="Yeti", place_name="Student Union",
        lat=37.4241, lng=-122.1705,
        occurred_from="2026-12-17T20:00:00+00:00", occurred_to=None,
        secret_details="Scuff near handle", pair_key=None,
    ),
    SeedItem(
        key="L15", owner_id="u29", kind="lost", category="other",
        title="Silver umbrella",
        description="Compact folding grey-silver umbrella",
        colour="Silver", brand="Totes", place_name="Main Library",
        lat=37.4266, lng=-122.1670,
        occurred_from="2026-12-16T10:00:00+00:00", occurred_to="2026-12-16T12:00:00+00:00",
        secret_details="Broken wrist strap", pair_key=None,
    ),
    SeedItem(
        key="F15", owner_id="u30", kind="found", category="other",
        title="Tortoiseshell sunglasses",
        description="Brown tortoiseshell frames in soft pouch",
        colour="Brown", brand="Ray-Ban", place_name="Dining Commons",
        lat=37.4252, lng=-122.1731,
        occurred_from="2026-12-16T13:00:00+00:00", occurred_to=None,
        secret_details="Microfiber cloth inside", pair_key=None,
    ),
]
