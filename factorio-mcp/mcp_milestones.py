"""Square-1 milestone quest DAG + declarative snapshot evaluator (#813).

Pure Python (no Factorio / no RCON). ``MILESTONES`` is the signed plan's
bite-sized single-goal quest table (docs/plans/813-milestone-quest-dag.md,
plan PR #815 @ ``3c2aa31``); ``evaluate_snapshot`` turns a read-only
``factogent.milestone_snapshot`` payload into completed ids + ``progress``
fractions + ``missing[]`` diagnostics; ``recommended_milestone`` keeps a
partially started quest sticky until it is finished.

#818 fold-in: every automated-science quest requires BOTH ``produced`` AND
``consumed`` flow — hand-fed / gifted packs cannot complete a science quest
(offline pinning test covers both directions; live rejection fixture in
test_live_core.py). #235 collision (disclosed in PR + staging doc): agent
hand-crafts credit the SAME force production stats the snapshot reads, so
"produced" includes hand-craft credit; full crafted-not-produced enforcement
is a consultant ruling at #818 closure. ``skills`` is empty for this slice —
the player/QA skills switch over in the named #814 follow-up.

#873 fold-in: the 21 throughput/scaled-science milestones after Tier 0 are
**rate-only** (no ``OR total``; ``steel-smelting`` total → 0.2/s) with
thresholds strictly above hand-craft + 1 factory (#235 credit semantics),
and flow checks read ``effective = max(live 1m rate, latched
peak_*_per_sec)`` — the mod's quest-agnostic ``peak_1m`` high-water latch
(``milestone_snapshot.lua`` + 10s ``on_nth_tick(600)`` sampler) — so a
backed-up belt never un-completes a latched milestone. ``circuit-mall``
(#875) stays total-only (belt-mall-style bootstrap island).

#882 fold-in: 9 of the 11 placement-only milestones now verify a working
setup (``placed_connected`` / ``placed_armed`` snapshot sections +
``fluid_produced_all`` / ``fluid_produced_any`` total-only fluid conjuncts),
and the Tier 4 optional ``nuclear-power`` leaf joins the DAG.
``scale-mining`` and ``electric-mining`` now use ``_placed_to_belt`` and the
steam branch of ``power-expansion`` uses ``_placed_from_belt_inserter``
(#866, #870, and #889 are closed). Fluid checks are total-only bootstrap/working proofs — no fluid
``peak_1m`` latching (the mod's latch stays item-only).
"""

from __future__ import annotations

from dataclasses import dataclass


# --------------------------------------------------------------------------
# Check primitives
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RateOrTotal:
    """Production/consumption requirement: rate OR lifetime total.

    ``min_per_sec`` uses the 1m window rate (0 = total-only check);
    ``min_total`` is the lifetime fallback/threshold (0 = rate-only).
    #873: rate checks read ``max(live 1m rate, latched peak_*_per_sec)``
    from the snapshot; the 21 post-Tier-0 throughput/science quests are
    rate-only (``min_total=0``) above hand-craft + 1 factory.
    """

    item: str
    min_per_sec: float = 0.0
    min_total: int = 0


@dataclass(frozen=True)
class PlacedReq:
    """Placed-entity requirement; ``entities`` ORs across tiers.

    ``label`` is the short human name used in ``missing[]`` lines
    (derived from ``entities`` when empty). #882: ``connected`` / ``armed``
    read the ``placed_connected`` / ``placed_armed`` snapshot sections
    (wired into an electric network / live-armed turret) instead of the
    raw ``placed`` counts. #866/#870: ``belt_fed`` /
    ``belt_inserter_fed`` read ``placed_to_belt`` /
    ``placed_from_belt_inserter`` (powered drills dropping onto a belt /
    belt-inserter-fed boilers). At most one flag is set per requirement.
    """

    entities: tuple[str, ...]
    min_count: int = 1
    label: str = ""
    connected: bool = False
    armed: bool = False
    belt_fed: bool = False
    belt_inserter_fed: bool = False


@dataclass(frozen=True)
class MilestoneCheck:
    """One quest's declarative live-check (AND across conjunct groups)."""

    agent_alive: bool = False
    produced_all: tuple[RateOrTotal, ...] = ()
    produced_any: tuple[RateOrTotal, ...] = ()
    consumed_all: tuple[RateOrTotal, ...] = ()
    # #882 fluid flow (snapshot ``fluid_production`` section): total-only
    # bootstrap/working proofs — no peak latch on fluid rows (peak reads 0).
    fluid_produced_all: tuple[RateOrTotal, ...] = ()
    fluid_produced_any: tuple[RateOrTotal, ...] = ()
    placed_all: tuple[PlacedReq, ...] = ()
    # OR across alternative setups (steam/solar/nuclear power paths).
    placed_any: tuple[tuple[PlacedReq, ...], ...] = ()
    victory: bool = False


@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    tier: int
    prerequisites: tuple[str, ...]
    skills: tuple[str, ...]
    check: MilestoneCheck
    hint: str = ""
    optional: bool = False
    surface: str = "nauvis"


# Common entity-tier groups (plan: "Quest DAG" section).
POLE_NAMES = (
    "small-electric-pole",
    "medium-electric-pole",
    "big-electric-pole",
    "substation",
)
FURNACE_NAMES = (
    "stone-furnace",
    "steel-furnace",
    "electric-furnace",
    "foundry",
)
ELECTRIC_DRILL_NAMES = ("electric-mining-drill", "big-mining-drill")
ALL_DRILL_NAMES = ("burner-mining-drill", *ELECTRIC_DRILL_NAMES)
ASSEMBLER_NAMES = (
    "assembling-machine-1",
    "assembling-machine-2",
    "assembling-machine-3",
)
LAB_NAMES = ("lab", "biolab")
TURRET_NAMES = ("gun-turret", "laser-turret", "flamethrower-turret")
CHEST_NAMES = ("wooden-chest", "iron-chest", "steel-chest")
INSERTER_NAMES = (
    "burner-inserter",
    "inserter",
    "long-handed-inserter",
    "fast-inserter",
    "bulk-inserter",
    "stack-inserter",
)


def _prod(item: str, rate: float = 0.0, total: int = 0) -> RateOrTotal:
    return RateOrTotal(item=item, min_per_sec=rate, min_total=total)


def _placed(names: tuple[str, ...], count: int, label: str) -> PlacedReq:
    return PlacedReq(entities=names, min_count=count, label=label)


def _placed_connected(
    names: tuple[str, ...], count: int, label: str
) -> PlacedReq:
    """#882: count only entities wired into an electric network."""
    return PlacedReq(
        entities=names, min_count=count, label=label, connected=True
    )


def _placed_armed(names: tuple[str, ...], count: int, label: str) -> PlacedReq:
    """#882: count only live/armed turrets (ammo / powered / fluid-loaded)."""
    return PlacedReq(
        entities=names, min_count=count, label=label, armed=True
    )


def _placed_to_belt(
    names: tuple[str, ...], count: int, label: str
) -> PlacedReq:
    """#866: count only powered entities whose drop_position is on a belt."""
    return PlacedReq(
        entities=names, min_count=count, label=label, belt_fed=True
    )


def _placed_from_belt_inserter(
    names: tuple[str, ...], count: int, label: str
) -> PlacedReq:
    """#870: count only entities fed by a player-force belt -> inserter."""
    return PlacedReq(
        entities=names, min_count=count, label=label, belt_inserter_fed=True
    )


# --------------------------------------------------------------------------
# Quest table (signed plan PR #815 @ 3c2aa31; #818 produced+consumed science)
# --------------------------------------------------------------------------

MILESTONES: tuple[Milestone, ...] = (
    # --- Tier 0: spawn + bootstrap mining/smelting ---
    Milestone(id="spawn", title="Spawn the agent", tier=0,
        summary="The mod-managed agent character exists (reads never spawn it).",
        hint="Perform any character action (e.g. move) to spawn the agent character on Nauvis.",
        prerequisites=(), skills=(),
        check=MilestoneCheck(agent_alive=True)),
    Milestone(id="mine-iron", title="Mine iron ore", tier=0,
        summary="Produce 10+ iron ore (mining counts as production).",
        hint="Locate the nearest iron patch and bootstrap mining with a burner drill (or minimal starter hand-mining to craft one).",
        prerequisites=("spawn",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("iron-ore", total=10),))),
    Milestone(id="mine-copper", title="Mine copper ore", tier=0,
        summary="Produce 10+ copper ore.",
        hint="Locate the nearest copper patch and place a burner mining drill (or mine starter ore to bootstrap one).",
        prerequisites=("spawn",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("copper-ore", total=10),))),
    Milestone(id="mine-coal", title="Mine coal", tier=0,
        summary="Produce 10+ coal.",
        hint="Automate coal gathering early with a self-feeding burner drill pair (or burner drills looping coal) to supply furnaces and boilers.",
        prerequisites=("spawn",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("coal", total=10),))),
    Milestone(id="mine-stone", title="Mine stone", tier=0,
        summary="Produce 10+ stone.",
        hint="Place 1 burner mining drill outputting directly into a chest on stone so stone stockpiles passively for crafting stone furnaces before scaling smelting.",
        prerequisites=("spawn",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("stone", total=10),))),
    Milestone(id="smelt-iron", title="Smelt iron plates", tier=0,
        summary="Place 4+ mining drills and 4+ furnaces, and produce 50+ iron plates.",
        hint="Set up 4+ burner mining drills direct-inserting into 4+ stone furnaces on iron (fueled by your automated coal gathering) so iron plates smelt passively.",
        prerequisites=("mine-iron",),
        skills=(), check=MilestoneCheck(
            placed_all=(
                _placed(ALL_DRILL_NAMES, 4, "mining drills"),
                _placed(FURNACE_NAMES, 4, "furnaces"),
            ),
            produced_all=(_prod("iron-plate", total=50),))),
    Milestone(id="smelt-copper", title="Smelt copper plates", tier=0,
        summary="Produce 10+ copper plates.",
        hint="Direct-insert burner drill(s) into coal-fueled stone furnace(s) on copper for starter copper plates.",
        prerequisites=("mine-copper",),
        skills=(), check=MilestoneCheck(produced_all=(_prod("copper-plate", total=10),))),
    # --- Tier 1: steam power + first science + early automation ---
    Milestone(id="steam-power", title="Steam power island", tier=1,
        summary="Working steam island: 1 offshore-pump, 1 boiler, 1 wired "
        "steam-engine, 1 pole, and 10+ steam produced.",
        hint="Connect a coastal offshore-pump via pipe to a coal-fueled boiler directly feeding a steam-engine, with an electric pole covering the engine.",
        prerequisites=("smelt-iron", "smelt-copper", "mine-coal"), skills=(),
        check=MilestoneCheck(placed_all=(
            _placed(("offshore-pump",), 1, "offshore-pump"),
            _placed(("boiler",), 1, "boiler"),
            _placed_connected(("steam-engine",), 1, "wired steam-engine"),
            _placed(POLE_NAMES, 1, "electric poles")),
            fluid_produced_all=(_prod("steam", total=10),)),
    ),
    Milestone(id="red-science-start", title="First red science", tier=1,
        summary="Produce AND consume 10 automation science packs (#818: "
        "hand-fed packs never count). Requires a minimal red-pack production "
        "line — an assembler making packs plus labs burning them — not just "
        "packs in hand.",
        hint="Power a lab and start research; automate iron gears -> automation science packs in assemblers feeding the lab so packs are produced and consumed.",
        prerequisites=("steam-power", "smelt-iron", "smelt-copper"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("automation-science-pack", total=10),),
            consumed_all=(_prod("automation-science-pack", total=10),))),
    Milestone(id="electric-mining", title="Electric mining", tier=1,
        summary="Place at least 4 powered electric or big mining drills "
        "dropping onto a belt.",
        hint="Place 4+ powered electric mining drills on an ore patch outputting onto a shared transport belt toward your smelting area.",
        prerequisites=("red-science-start",), skills=(),
        check=MilestoneCheck(
            placed_all=(
                _placed_to_belt(
                    ELECTRIC_DRILL_NAMES,
                    4,
                    "powered electric drills dropping onto a belt",
                ),
            ))),
    Milestone(id="belt-mall", title="Belt mini-mall", tier=1,
        summary="Build a powered box-fed belt island (input chest -> gear "
        "assembler + belt assembler -> output chest) and produce 50+ "
        "transport belts for furnace stacks.",
        hint="Box-fed 2-assembler island: iron plates in input chest -> gear assembler -> belt assembler -> output chest, powered by electric poles, making belts passively while you build.",
        prerequisites=("red-science-start",), skills=(),
        check=MilestoneCheck(
            placed_all=(
                _placed_connected(ASSEMBLER_NAMES, 2, "wired assemblers"),
                _placed(CHEST_NAMES, 2, "chests"),
                _placed(INSERTER_NAMES, 3, "inserters"),
            ),
            produced_all=(_prod("transport-belt", total=50),))),
    Milestone(id="circuit-mall", title="Circuit mini-mall", tier=1,
        summary="Build a powered box-fed circuit island (input chest -> "
        "copper-cable assembler -> green-circuit assembler -> output chest) "
        "and produce 50+ electronic circuits.",
        hint="Box-fed 2-assembler island next to your belt mall: copper + iron plates in chest -> copper-cable assembler -> electronic-circuit assembler -> output chest, powered by electric poles, making circuits passively for drills, inserters, and assemblers.",
        prerequisites=("belt-mall",), skills=(),
        check=MilestoneCheck(
            placed_all=(
                _placed_connected(ASSEMBLER_NAMES, 4, "wired assemblers"),
                _placed(CHEST_NAMES, 4, "chests"),
                _placed(INSERTER_NAMES, 6, "inserters"),
            ),
            produced_all=(_prod("electronic-circuit", total=50),))),
    Milestone(id="iron-smelt-line", title="Iron smelting line", tier=1,
        summary="Place 4+ furnaces; produce iron plate 1.0/s (#873: "
        "rate-only).",
        hint="Build a belt-fed furnace column: iron ore + coal belted into 4+ stone/steel furnaces outputting iron plates onto a shared output belt.",
        prerequisites=("electric-mining", "circuit-mall", "mine-stone"), skills=(),
        check=MilestoneCheck(
            placed_all=(_placed(FURNACE_NAMES, 4, "furnaces"),),
            produced_all=(_prod("iron-plate", 1.0),))),
    Milestone(id="copper-smelt-line", title="Copper smelting line", tier=1,
        summary="Place 4+ furnaces; produce copper plate 1.0/s (#873: "
        "rate-only).",
        hint="Build a belt-fed furnace column: copper ore + coal belted into 4+ stone/steel furnaces outputting copper plates onto a shared output belt.",
        prerequisites=("electric-mining", "circuit-mall", "mine-stone"), skills=(),
        check=MilestoneCheck(
            placed_all=(_placed(FURNACE_NAMES, 4, "furnaces"),),
            produced_all=(_prod("copper-plate", 1.0),))),
    # --- Tier 2: scaled red science + circuits + steel + defense ---
    Milestone(id="red-science-scaled", title="Scaled red science", tier=2,
        summary="Place 2+ labs; produce AND consume automation packs 0.4/s "
        "(#818: production AND consumption both required; #873: rate-only).",
        hint="Start with a box-fed red-science + lab mini-mall running passively, then belt iron and copper plates into dedicated gear + red-science assemblers feeding 2+ powered labs.",
        prerequisites=("electric-mining", "iron-smelt-line",
                       "copper-smelt-line"), skills=(),
        check=MilestoneCheck(
            placed_all=(_placed(LAB_NAMES, 2, "labs"),),
            produced_all=(_prod("automation-science-pack", 0.4),),
            consumed_all=(_prod("automation-science-pack", 0.4),))),
    Milestone(id="green-circuits", title="Electronic circuits", tier=2,
        summary="Produce electronic circuits 2.0/s (#873: rate-only).",
        hint="Direct-insert copper-cable assemblers (3:2 ratio) with belted iron plates into electronic-circuit assemblers outputting onto a belt.",
        prerequisites=("iron-smelt-line", "copper-smelt-line"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("electronic-circuit", 2.0),))),
    Milestone(id="steel-smelting", title="Steel smelting", tier=2,
        summary="Produce steel plate 0.2/s (#873: rate-only; steel is "
        "furnace-only, not hand-craftable).",
        hint="Feed iron plates (from your iron belt or direct-inserted from iron furnaces) into coal-fueled furnaces smelting steel plate.",
        prerequisites=("iron-smelt-line",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("steel-plate", 0.2),))),
    Milestone(id="defense", title="Basic defense", tier=2,
        summary="Place 10+ walls/gates and 4+ armed or powered turrets.",
        hint="Place gun/laser turrets with ammo (or power) behind stone walls guarding your mining and smelting perimeters.",
        prerequisites=("red-science-scaled",), skills=(),
        check=MilestoneCheck(placed_all=(
            # 2.1 canonical names (the 1.x "wall" wood variant was removed
            # in 2.0; count_entities_filtered rejects unknown names).
            _placed(("stone-wall", "gate"), 10, "walls/gates"),
            _placed_armed(TURRET_NAMES, 4, "armed/powered turrets"))),
        optional=True),
    Milestone(id="green-science-scaled", title="Scaled green science", tier=2,
        summary="Produce AND consume logistic packs 0.35/s (#818: production "
        "AND consumption both required; #873: rate-only).",
        hint="Automate transport-belt and inserter assemblers feeding logistic-science-pack assemblers, belted into your powered lab line.",
        prerequisites=("red-science-scaled", "green-circuits"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("logistic-science-pack", 0.35),),
            consumed_all=(_prod("logistic-science-pack", 0.35),))),
    # --- Tier 3: mid-game scale-up ---
    Milestone(id="scale-mining", title="Scale mining", tier=3,
        summary="Place at least 10 powered electric or big mining drills "
        "dropping onto a belt.",
        hint="Expand powered electric mining drills across iron, copper, and coal patches, all feeding belts to your smelting arrays.",
        prerequisites=("green-science-scaled",), skills=(),
        check=MilestoneCheck(
            placed_all=(
                _placed_to_belt(
                    ELECTRIC_DRILL_NAMES,
                    10,
                    "powered electric drills dropping onto a belt",
                ),
            ))),
    Milestone(id="scale-iron", title="Scale iron", tier=3,
        summary="Produce iron plate 2.5/s (#873: rate-only).",
        hint="Scale up your belt-fed iron smelting column (more stone or steel furnaces + sufficient iron ore drills) to sustain 2.5+ plates/s.",
        prerequisites=("green-science-scaled",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("iron-plate", 2.5),))),
    Milestone(id="scale-copper", title="Scale copper", tier=3,
        summary="Produce copper plate 2.0/s (#873: rate-only).",
        hint="Scale up your belt-fed copper smelting column to sustain 2+ plates/s for circuits and mid-game science.",
        prerequisites=("green-science-scaled",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("copper-plate", 2.0),))),
    Milestone(id="power-expansion", title="Power expansion", tier=3,
        summary="One of: 4 belt-fed boilers + 8 wired steam-engines, "
        "20 wired solar panels, or 1 nuclear reactor + 1 wired "
        "steam-turbine.",
        hint="Expand power generation (e.g. a coal-belted 4-boiler / 8-steam-engine column, a 20-panel solar field, or nuclear) so the grid stays out of brownout.",
        prerequisites=("green-science-scaled",), skills=(),
        check=MilestoneCheck(placed_any=(
            (_placed_from_belt_inserter(("boiler",), 4, "belt-fed boilers"),
             _placed_connected(("steam-engine",), 8, "wired steam-engines")),
            (_placed_connected(("solar-panel",), 20, "wired solar panels"),),
            (_placed(("nuclear-reactor",), 1, "nuclear reactor"),
             _placed_connected(("steam-turbine",), 1,
                               "wired steam-turbine"))))),
    Milestone(id="oil-processing", title="Oil processing", tier=3,
        summary="Place 1+ pumpjack, 1+ oil refinery, 2+ chemical plants, and "
        "refine 100+ petroleum gas.",
        hint="Place a powered pumpjack piped into an oil refinery and 2+ chemical plants (for plastic, sulfur, or sulfuric acid).",
        prerequisites=("green-science-scaled", "steel-smelting"), skills=(),
        check=MilestoneCheck(placed_all=(
            _placed(("pumpjack",), 1, "pumpjack"),
            _placed(("oil-refinery",), 1, "oil-refinery"),
            _placed(("chemical-plant",), 2, "chemical plants")),
            fluid_produced_all=(_prod("petroleum-gas", total=100),)),
    ),
    Milestone(id="red-circuits", title="Advanced circuits", tier=3,
        summary="Produce advanced circuits 0.35/s (#873: rate-only).",
        hint="Automate plastic bars from petroleum + coal, then belt plastic, green circuits, and copper cable into advanced-circuit assemblers.",
        prerequisites=("oil-processing", "scale-copper"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("advanced-circuit", 0.35),))),
    Milestone(id="blue-science-scaled", title="Scaled blue science", tier=3,
        summary="Produce AND consume chemical packs 0.3/s (#818: production "
        "AND consumption both required; #873: rate-only).",
        hint="Automate engine units, sulfur, and advanced circuits into chemical-science-pack assemblers belted into your powered lab line.",
        prerequisites=("red-circuits", "power-expansion", "scale-mining",
                       "scale-iron"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("chemical-science-pack", 0.3),),
            consumed_all=(_prod("chemical-science-pack", 0.3),))),
    # --- Tier 4: late-Nauvis scale-up ---
    Milestone(id="robotics", title="Robotics", tier=4,
        summary="Place 1+ roboport; produce 10+ construction robots.",
        hint="Automate flying-robot-frames -> construction robots and place a powered roboport to establish a local construction network.",
        prerequisites=("blue-science-scaled",), skills=(),
        check=MilestoneCheck(
            placed_all=(_placed(("roboport",), 1, "roboport"),),
            produced_all=(_prod("construction-robot", total=10),)),
        optional=True),
    Milestone(id="scale-iron-2", title="Scale iron II", tier=4,
        summary="Produce iron plate 6.0/s (#873: rate-only).",
        hint="Expand iron smelting (steel/electric furnaces and extra mining capacity) to supply late-Nauvis steel, circuits, and rocket parts.",
        prerequisites=("blue-science-scaled",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("iron-plate", 6.0),))),
    Milestone(id="scale-copper-2", title="Scale copper II", tier=4,
        summary="Produce copper plate 4.0/s (#873: rate-only).",
        hint="Expand copper smelting to sustain 4+ plates/s for green/red/blue circuits and low-density structures.",
        prerequisites=("blue-science-scaled",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("copper-plate", 4.0),))),
    Milestone(id="scale-steel", title="Scale steel", tier=4,
        summary="Produce steel plate 0.5/s (#873: rate-only).",
        hint="Dedicate a belt-fed steel smelting line (iron plates -> steel furnaces) to sustain 0.5+ steel/s for purple/yellow science and silos.",
        prerequisites=("blue-science-scaled",), skills=(),
        check=MilestoneCheck(produced_all=(_prod("steel-plate", 0.5),))),
    Milestone(id="blue-circuits", title="Processing units", tier=4,
        summary="Produce processing units 0.15/s (#873: rate-only; "
        "processing units need sulfuric acid — not hand-craftable).",
        hint="Pipe sulfuric acid and belt green + red circuits into assembling-machine-2+ units crafting processing units.",
        prerequisites=("scale-iron-2", "scale-copper-2"), skills=(),
        check=MilestoneCheck(produced_all=(_prod("processing-unit", 0.15),))),
    Milestone(id="purple-science-scaled", title="Scaled purple science", tier=4,
        summary="Produce AND consume production packs 0.3/s (#818: "
        "production AND consumption both required; #873: rate-only).",
        hint="Automate rails, electric furnaces, and productivity modules into production-science-pack assemblers feeding your lab line.",
        prerequisites=("scale-steel", "scale-iron-2"), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("production-science-pack", 0.3),),
            consumed_all=(_prod("production-science-pack", 0.3),))),
    Milestone(id="yellow-science-scaled", title="Scaled yellow science", tier=4,
        summary="Produce AND consume utility packs 0.3/s (#818: production "
        "AND consumption both required; #873: rate-only).",
        hint="Automate processing units, flying-robot-frames, and low-density structures into utility-science-pack assemblers feeding your labs.",
        prerequisites=("blue-circuits",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("utility-science-pack", 0.3),),
            consumed_all=(_prod("utility-science-pack", 0.3),))),
    Milestone(id="rocket-silo", title="Rocket silo", tier=4,
        summary="Place 1+ rocket silo; produce 10+ rocket parts.",
        hint="Place a powered rocket silo and feed it low-density structures, processing units, and rocket fuel to build rocket parts.",
        prerequisites=("blue-circuits",), skills=(),
        check=MilestoneCheck(
            placed_all=(_placed(("rocket-silo",), 1, "rocket-silo"),),
            produced_all=(_prod("rocket-part", total=10),))),
    Milestone(id="space-science", title="Space science", tier=4,
        summary="Produce AND consume space packs 0.15/s (#818: production "
        "AND consumption both required; #873: rate-only).",
        hint="Build an orbital space platform harvesting/crushing asteroids into space science packs, drop them to Nauvis, and feed your labs.",
        prerequisites=("rocket-silo",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("space-science-pack", 0.15),),
            consumed_all=(_prod("space-science-pack", 0.15),))),
    # Optional leaf (#882): lightweight nuclear proof — does NOT absorb the
    # fuller uranium chain / stricter working-reactor proof of OPEN #857.
    # QA-loop containment: optional + tier 4, and recommended_milestone()
    # prefers non-optional quests, so the paused milestone-run loop's
    # recommendation order is unaffected.
    Milestone(id="nuclear-power", title="Nuclear power", tier=4,
        summary="Place 1+ nuclear reactor, 1+ heat exchanger, and 1+ wired "
        "steam turbine; produce uranium fuel cell and steam.",
        hint="Mine uranium ore with an electric drill fed sulfuric acid (it cannot be mined by hand or a burner drill), centrifuge the ore into U-235/U-238, assemble uranium fuel cells in an assembler (10 iron plates + 1 U-235 + 19 U-238 -> 10 cells), then fuel a nuclear reactor linked via heat pipes to heat exchangers and wired steam turbines.",
        prerequisites=("blue-science-scaled",), skills=(),
        check=MilestoneCheck(
            placed_all=(
                _placed(("nuclear-reactor",), 1, "nuclear reactor"),
                _placed(("heat-exchanger",), 1, "heat exchanger"),
                _placed_connected(("steam-turbine",), 1,
                                  "wired steam-turbine")),
            produced_all=(_prod("uranium-fuel-cell", total=1),),
            fluid_produced_all=(_prod("steam", total=100),)),
        optional=True),
    # --- Tier 5: Space Age parallel inner planets -> victory ---
    Milestone(id="vulcanus-foundry", title="Vulcanus foundry", tier=5,
        summary="Place 1+ wired foundry on Vulcanus; smelt 10+ molten iron "
        "or molten copper.",
        hint="Establish power and lava/calcite supply on Vulcanus and place a powered foundry for molten metal smelting.",
        prerequisites=("space-science",), skills=(), surface="vulcanus",
        check=MilestoneCheck(
            placed_all=(_placed_connected(("foundry",), 1, "wired foundry"),),
            fluid_produced_any=(
                _prod("molten-iron", total=10),
                _prod("molten-copper", total=10))),
    ),
    Milestone(id="vulcanus-tungsten", title="Vulcanus tungsten", tier=5,
        summary="Produce 10+ tungsten plate OR 10+ tungsten carbide.",
        hint="Mine tungsten ore with a big mining drill on Vulcanus and process it with molten iron/carbon into tungsten plate or carbide.",
        prerequisites=("vulcanus-foundry",), skills=(), surface="vulcanus",
        check=MilestoneCheck(produced_any=(
            _prod("tungsten-plate", total=10),
            _prod("tungsten-carbide", total=10)))),
    Milestone(id="metallurgic-science", title="Metallurgic science", tier=5,
        summary="Produce AND consume metallurgic packs 0.15/s (#818: "
        "production AND consumption both required; #873: rate-only).",
        hint="Automate metallurgic science packs on Vulcanus, ship them to Nauvis, and feed them into your powered labs.",
        prerequisites=("vulcanus-tungsten",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("metallurgic-science-pack", 0.15),),
            consumed_all=(_prod("metallurgic-science-pack", 0.15),))),
    Milestone(id="fulgora-em-plant", title="Fulgora EM plant", tier=5,
        summary="Place 1+ electromagnetic plant and 1+ recycler on Fulgora; "
        "recycle 10+ holmium ore.",
        hint="Set up lightning-collector power and scrap mining on Fulgora, then place a recycler and electromagnetic plant.",
        prerequisites=("space-science",), skills=(), surface="fulgora",
        check=MilestoneCheck(placed_all=(
            _placed(("electromagnetic-plant",), 1, "electromagnetic-plant"),
            _placed(("recycler",), 1, "recycler")),
            produced_all=(_prod("holmium-ore", total=10),)),
    ),
    Milestone(id="fulgora-superconductor", title="Fulgora superconductor", tier=5,
        summary="Produce 10+ superconductor OR 10+ supercapacitor.",
        hint="Recycle scrap for holmium ore on Fulgora, process holmium solution/plates, and craft superconductors or supercapacitors in an EM plant.",
        prerequisites=("fulgora-em-plant",), skills=(), surface="fulgora",
        check=MilestoneCheck(produced_any=(
            _prod("superconductor", total=10),
            _prod("supercapacitor", total=10)))),
    Milestone(id="electromagnetic-science", title="Electromagnetic science", tier=5,
        summary="Produce AND consume electromagnetic packs 0.15/s (#818: "
        "production AND consumption both required; #873: rate-only).",
        hint="Automate electromagnetic science packs on Fulgora, ship them to Nauvis, and feed them into your powered labs.",
        prerequisites=("fulgora-superconductor",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("electromagnetic-science-pack", 0.15),),
            consumed_all=(_prod("electromagnetic-science-pack", 0.15),))),
    Milestone(id="gleba-biochamber", title="Gleba biochamber", tier=5,
        summary="Place 1+ biochamber and 1+ agricultural tower on Gleba; "
        "produce 10+ nutrients.",
        hint="Place an agricultural tower on fertile Gleba soil and a nutrient-fed biochamber with spoilage handling.",
        prerequisites=("space-science",), skills=(), surface="gleba",
        check=MilestoneCheck(placed_all=(
            _placed(("biochamber",), 1, "biochamber"),
            _placed(("agricultural-tower",), 1, "agricultural-tower")),
            produced_all=(_prod("nutrients", total=10),)),
    ),
    Milestone(id="gleba-carbon-fiber", title="Gleba carbon fiber", tier=5,
        summary="Produce at least 10 carbon fiber on Gleba.",
        hint="Process yumako/jellynut into yumako mash, bioflux, and carbon on Gleba to automate carbon fiber in biochambers.",
        prerequisites=("gleba-biochamber",), skills=(), surface="gleba",
        check=MilestoneCheck(produced_all=(_prod("carbon-fiber", total=10),))),
    Milestone(id="agricultural-science", title="Agricultural science", tier=5,
        summary="Produce AND consume agricultural packs 0.15/s (#818: "
        "production AND consumption both required; #873: rate-only).",
        hint="Automate pentapod-egg + bioflux agricultural science on Gleba, ship fresh packs to Nauvis, and burn them in labs before spoilage.",
        prerequisites=("gleba-carbon-fiber",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("agricultural-science-pack", 0.15),),
            consumed_all=(_prod("agricultural-science-pack", 0.15),))),
    Milestone(id="aquilo-cryo-plant", title="Aquilo cryo plant", tier=5,
        summary="Place 1+ wired cryogenic plant and 10+ heat pipes on "
        "Aquilo; produce 10+ fluoroketone-hot.",
        hint="Run heating towers and heat pipes across Aquilo ice platforms to thaw machines, then run a powered cryogenic plant on the ammonia route: separate ammoniacal solution into ammonia and feed it (plus fluorine, lithium, and solid fuel) into the plant's fluoroketone recipe.",
        prerequisites=("metallurgic-science", "electromagnetic-science",
                       "agricultural-science", "purple-science-scaled",
                       "yellow-science-scaled"), skills=(), surface="aquilo",
        check=MilestoneCheck(placed_all=(
            _placed_connected(("cryogenic-plant",), 1,
                              "wired cryogenic-plant"),
            _placed(("heat-pipe",), 10, "heat pipes")),
            # Fluoroketone-hot is the cryogenic plant's exclusive recipe
            # output, so its production proves the cryo plant itself ran;
            # ammonia is an INPUT (ammoniacal-solution separation would
            # prove the wrong machine — #882 audit). (#882)
            fluid_produced_all=(_prod("fluoroketone-hot", total=10),)),
    ),
    Milestone(id="aquilo-quantum", title="Aquilo quantum processors", tier=5,
        summary="Produce at least 10 quantum processors on Aquilo.",
        hint="Combine imported planetary intermediates with Aquilo lithium/fluoroketone in heated cryogenic plants to craft quantum processors.",
        prerequisites=("aquilo-cryo-plant",), skills=(), surface="aquilo",
        check=MilestoneCheck(
            produced_all=(_prod("quantum-processor", total=10),))),
    Milestone(id="cryogenic-science", title="Cryogenic science", tier=5,
        summary="Produce AND consume cryogenic packs 0.15/s (#818: "
        "production AND consumption both required; #873: rate-only).",
        hint="Automate cryogenic science packs on Aquilo, ship them to Nauvis, and feed them into your powered lab line.",
        prerequisites=("aquilo-quantum",), skills=(),
        check=MilestoneCheck(
            produced_all=(_prod("cryogenic-science-pack", 0.15),),
            consumed_all=(_prod("cryogenic-science-pack", 0.15),))),
    Milestone(id="fusion-power", title="Fusion power", tier=5,
        summary="Place 1+ fusion reactor and 1+ wired fusion generator; "
        "produce 10+ fusion plasma.",
        hint="Place a fusion reactor fed with fusion power cells and fluoroketone coolant directly linked to a fusion generator.",
        prerequisites=("cryogenic-science",), skills=(),
        check=MilestoneCheck(placed_all=(
            _placed(("fusion-reactor",), 1, "fusion-reactor"),
            _placed_connected(("fusion-generator",), 1,
                              "wired fusion-generator")),
            fluid_produced_all=(_prod("fusion-plasma", total=10),)),
    ),
    Milestone(id="victory", title="Victory", tier=5,
        summary="Factorio 2.1 Space Age victory (game.finished; never "
        "achievements).",
        hint="Build a fusion-powered, railgun-armed space platform and pilot it past the Solar System Edge to trigger game victory.",
        prerequisites=("fusion-power",), skills=(),
        check=MilestoneCheck(victory=True)),
)

MILESTONE_BY_ID: dict[str, Milestone] = {ms.id: ms for ms in MILESTONES}

#: The 11 automated-science quests carrying the #818 produced+consumed AND.
SCIENCE_QUEST_IDS = frozenset(
    {
        "red-science-start",
        "red-science-scaled",
        "green-science-scaled",
        "blue-science-scaled",
        "purple-science-scaled",
        "yellow-science-scaled",
        "space-science",
        "metallurgic-science",
        "electromagnetic-science",
        "agricultural-science",
        "cryogenic-science",
    }
)


# --------------------------------------------------------------------------
# Graph helpers (pure)
# --------------------------------------------------------------------------


def _topo_order() -> list[str]:
    """Kahn topological sort of quest ids (prerequisites first)."""
    indegree = {ms.id: len(ms.prerequisites) for ms in MILESTONES}
    children: dict[str, list[str]] = {ms.id: [] for ms in MILESTONES}
    for ms in MILESTONES:
        for prereq in ms.prerequisites:
            children[prereq].append(ms.id)
    # Deterministic: DAG declaration order within each ready batch.
    rank = {ms.id: i for i, ms in enumerate(MILESTONES)}
    ready = sorted((mid for mid, deg in indegree.items() if deg == 0),
                   key=lambda mid: rank[mid])
    order: list[str] = []
    while ready:
        mid = ready.pop(0)
        order.append(mid)
        for child in children[mid]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
        ready.sort(key=lambda m: rank[m])
    return order


def validate_dag() -> None:
    """Raise ValueError on duplicate ids, missing hints, dangling/self prereqs, cycles."""
    seen: set[str] = set()
    for ms in MILESTONES:
        if ms.id in seen:
            raise ValueError(f"duplicate milestone id: {ms.id}")
        seen.add(ms.id)
        if not ms.hint.strip():
            raise ValueError(f"{ms.id}: missing hint")
        for prereq in ms.prerequisites:
            if prereq not in MILESTONE_BY_ID:
                raise ValueError(
                    f"{ms.id}: unknown prerequisite {prereq}"
                )
            if prereq == ms.id:
                raise ValueError(f"{ms.id}: self prerequisite")
    if len(_topo_order()) != len(MILESTONES):
        raise ValueError("milestone DAG has a cycle")


def unlocks_of(milestone_id: str) -> list[str]:
    """Quest ids that list ``milestone_id`` as a prerequisite (DAG order)."""
    return [ms.id for ms in MILESTONES if milestone_id in ms.prerequisites]


def available_milestones(completed: frozenset[str] | set[str]) -> list[str]:
    """Quest ids that are neither done nor prerequisite-blocked (DAG order)."""
    return [
        ms.id
        for ms in MILESTONES
        if ms.id not in completed
        and all(prereq in completed for prereq in ms.prerequisites)
    ]


def status_of(milestone_id: str, completed: frozenset[str] | set[str]) -> str:
    """``done`` / ``available`` / ``locked`` for one quest."""
    if milestone_id in completed:
        return "done"
    ms = MILESTONE_BY_ID[milestone_id]
    if all(prereq in completed for prereq in ms.prerequisites):
        return "available"
    return "locked"


def path_to(target_id: str, completed: frozenset[str] | set[str]) -> list[str]:
    """Ordered remaining quest chain to reach ``target_id`` (DAG order).

    Empty when the target is already completed; otherwise every incomplete
    transitive prerequisite followed by the target itself.
    """
    if target_id not in MILESTONE_BY_ID:
        raise KeyError(target_id)
    if target_id in completed:
        return []
    needed: set[str] = set()
    stack = [target_id]
    while stack:
        current = stack.pop()
        for prereq in MILESTONE_BY_ID[current].prerequisites:
            if prereq not in needed:
                needed.add(prereq)
                stack.append(prereq)
    needed.add(target_id)
    return [mid for mid in _topo_order() if mid in needed and mid not in completed]


def recommended_milestone(
    available: frozenset[str] | set[str],
    progress_by_id: dict[str, float],
) -> str | None:
    """Sticky focus pin: lowest tier, highest partial progress, DAG order.

    Non-optional available quests first; optional only when no non-optional
    remain. None when nothing is available.
    """
    rank = {ms.id: i for i, ms in enumerate(MILESTONES)}
    pool = [
        ms
        for ms in MILESTONES
        if ms.id in available and not ms.optional
    ]
    if not pool:
        pool = [
            ms
            for ms in MILESTONES
            if ms.id in available and ms.optional
        ]
    if not pool:
        return None
    pool.sort(
        key=lambda ms: (ms.tier, -progress_by_id.get(ms.id, 0.0), rank[ms.id])
    )
    return pool[0].id


# --------------------------------------------------------------------------
# Snapshot evaluation
# --------------------------------------------------------------------------


def _flow_row(snapshot: dict, surface: str, item: str) -> dict:
    production = snapshot.get("production")
    if not isinstance(production, dict):
        return {}
    by_surface = production.get(surface)
    if not isinstance(by_surface, dict):
        return {}
    row = by_surface.get(item)
    return row if isinstance(row, dict) else {}


def _fluid_flow_row(snapshot: dict, surface: str, item: str) -> dict:
    """#882: one fluid's row from the ``fluid_production`` section.

    Sibling of ``_flow_row`` (which reads ``production`` and has no section
    param). Fluid rows carry no ``peak_*`` fields — ``_flow_ratio`` reads
    them as 0, so total-only fluid conjuncts behave like pre-#873 totals.
    """
    fluids = snapshot.get("fluid_production")
    if not isinstance(fluids, dict):
        return {}
    by_surface = fluids.get(surface)
    if not isinstance(by_surface, dict):
        return {}
    row = by_surface.get(item)
    return row if isinstance(row, dict) else {}


def _flow_ratio(
    row: dict, req: RateOrTotal, direction: str
) -> tuple[bool, float, float, float, int]:
    """(passed, progress ratio, live rate, latched peak, total) for one
    conjunct.

    #873: rate checks read ``effective = max(per, peak)`` — the mod latches
    the 1-minute high-water mark (``peak_*_per_sec``), so a backed-up belt
    never un-completes a latched milestone. ``peak`` falls back to 0 when
    absent (older fixtures): live-only behaviour.
    """
    per = float(row.get(f"{direction}_per_sec", 0) or 0)
    peak = float(row.get(f"peak_{direction}_per_sec", 0) or 0)
    total = int(row.get(f"{direction}_total", 0) or 0)
    effective = max(per, peak)
    rate_ok = req.min_per_sec > 0 and effective >= req.min_per_sec
    total_ok = req.min_total > 0 and total >= req.min_total
    if req.min_per_sec <= 0 and req.min_total <= 0:
        return True, 1.0, per, peak, total  # degenerate: no threshold set
    ratios: list[float] = []
    if req.min_per_sec > 0:
        ratios.append(min(1.0, effective / req.min_per_sec))
    if req.min_total > 0:
        ratios.append(min(1.0, total / req.min_total))
    return (rate_ok or total_ok), max(ratios), per, peak, total


def _flow_missing(
    req: RateOrTotal, direction: str, per: float, total: int,
    peak: float = 0.0,
) -> str:
    if req.min_per_sec > 0:
        if peak > per:
            # #873: latch above live — show both rates (display-only suffix).
            return (
                f"{direction}:{req.item} {per:.2f}/s "
                f"(peak {peak:.2f}/s) / {req.min_per_sec:g}/s"
            )
        if req.min_total > 0:
            return (
                f"{direction}:{req.item} {per:.2f}/{req.min_per_sec:g} "
                f"per_sec (total {total}/{req.min_total})"
            )
        return f"{direction}:{req.item} {per:.2f}/{req.min_per_sec:g} per_sec"
    return f"{direction}:{req.item} total {total}/{req.min_total}"


def _placed_label(req: PlacedReq) -> str:
    return req.label or ("/".join(req.entities) if req.entities else "?")


def _placed_ratio(counts: dict, req: PlacedReq) -> tuple[bool, float, int]:
    count = 0
    for name in req.entities:
        value = counts.get(name)
        if isinstance(value, (int, float)):
            count += int(value)
    passed = count >= req.min_count
    ratio = min(1.0, count / req.min_count) if req.min_count > 0 else 1.0
    return passed, ratio, count


def _evaluate_check(
    check: MilestoneCheck, snapshot: dict, surface: str
) -> tuple[bool, list[str], float]:
    """(passed, missing[] lines, progress 0.0..1.0) for one quest check."""
    missing: list[str] = []
    ratios: list[float] = []
    placed_counts = {}
    placed = snapshot.get("placed")
    if isinstance(placed, dict):
        row = placed.get(surface)
        if isinstance(row, dict):
            placed_counts = row
    # #882: wired / armed sections fall back to empty dicts when absent
    # (older fixtures + pre-#882 mod builds simply read as zero).
    connected_counts = {}
    placed_connected = snapshot.get("placed_connected")
    if isinstance(placed_connected, dict):
        row = placed_connected.get(surface)
        if isinstance(row, dict):
            connected_counts = row
    armed_counts = {}
    placed_armed = snapshot.get("placed_armed")
    if isinstance(placed_armed, dict):
        row = placed_armed.get(surface)
        if isinstance(row, dict):
            armed_counts = row
    belt_fed_counts = {}
    placed_to_belt = snapshot.get("placed_to_belt")
    if isinstance(placed_to_belt, dict):
        row = placed_to_belt.get(surface)
        if isinstance(row, dict):
            belt_fed_counts = row
    belt_ins_counts = {}
    placed_from_belt_ins = snapshot.get("placed_from_belt_inserter")
    if isinstance(placed_from_belt_ins, dict):
        row = placed_from_belt_ins.get(surface)
        if isinstance(row, dict):
            belt_ins_counts = row

    def _counts_for(req: PlacedReq) -> dict:
        if req.belt_fed:
            return belt_fed_counts
        if req.belt_inserter_fed:
            return belt_ins_counts
        if req.armed:
            return armed_counts
        if req.connected:
            return connected_counts
        return placed_counts

    def _placed_prefix(req: PlacedReq) -> str:
        if req.belt_fed:
            return "placed_to_belt"
        if req.belt_inserter_fed:
            return "placed_from_belt_inserter"
        return "placed"

    if check.agent_alive:
        alive = bool(snapshot.get("agent_alive"))
        ratios.append(1.0 if alive else 0.0)
        if not alive:
            missing.append("agent: no agent character alive")
    if check.victory:
        won = bool(snapshot.get("victory"))
        ratios.append(1.0 if won else 0.0)
        if not won:
            missing.append("victory: game not finished")

    for req in check.produced_all:
        row = _flow_row(snapshot, surface, req.item)
        passed, ratio, per, peak, total = _flow_ratio(row, req, "produced")
        ratios.append(ratio)
        if not passed:
            missing.append(_flow_missing(req, "produced", per, total, peak))
    for req in check.consumed_all:
        row = _flow_row(snapshot, surface, req.item)
        passed, ratio, per, peak, total = _flow_ratio(row, req, "consumed")
        ratios.append(ratio)
        if not passed:
            missing.append(_flow_missing(req, "consumed", per, total, peak))
    # #882 fluid conjuncts: same 5-tuple ratio path; missing lines carry the
    # fluid_produced: prefix (arg order req, direction, per, total, peak).
    for req in check.fluid_produced_all:
        row = _fluid_flow_row(snapshot, surface, req.item)
        passed, ratio, per, peak, total = _flow_ratio(row, req, "produced")
        ratios.append(ratio)
        if not passed:
            missing.append(
                _flow_missing(req, "fluid_produced", per, total, peak)
            )
    if check.fluid_produced_any:
        best_ratio = 0.0
        best_missing: list[str] = []
        any_passed = False
        for req in check.fluid_produced_any:
            row = _fluid_flow_row(snapshot, surface, req.item)
            passed, ratio, per, peak, total = _flow_ratio(
                row, req, "produced"
            )
            if passed:
                any_passed = True
            if ratio > best_ratio:
                best_ratio = ratio
                best_missing = [
                    _flow_missing(req, "fluid_produced", per, total, peak)
                ]
            elif ratio == best_ratio:
                best_missing.append(
                    _flow_missing(req, "fluid_produced", per, total, peak)
                )
        ratios.append(best_ratio)
        if not any_passed:
            missing.extend(best_missing)
    if check.produced_any:
        best_ratio = 0.0
        best_missing: list[str] = []
        any_passed = False
        for req in check.produced_any:
            row = _flow_row(snapshot, surface, req.item)
            passed, ratio, per, peak, total = _flow_ratio(
                row, req, "produced"
            )
            if passed:
                any_passed = True
            if ratio > best_ratio:
                best_ratio = ratio
                best_missing = [
                    _flow_missing(req, "produced", per, total, peak)
                ]
            elif ratio == best_ratio:
                best_missing.append(
                    _flow_missing(req, "produced", per, total, peak)
                )
        ratios.append(best_ratio)
        if not any_passed:
            missing.extend(best_missing)
    for req in check.placed_all:
        passed, ratio, count = _placed_ratio(_counts_for(req), req)
        ratios.append(ratio)
        if not passed:
            prefix = _placed_prefix(req)
            missing.append(
                f"{prefix}:{_placed_label(req)} {count}/{req.min_count}"
            )
    if check.placed_any:
        best_ratio = 0.0
        best_missing: list[str] = []
        any_passed = False
        for alt in check.placed_any:
            alt_ratios: list[float] = []
            alt_missing: list[str] = []
            alt_passed = True
            for req in alt:
                passed, ratio, count = _placed_ratio(_counts_for(req), req)
                alt_ratios.append(ratio)
                if not passed:
                    alt_passed = False
                    prefix = _placed_prefix(req)
                    alt_missing.append(
                        f"{prefix}:{_placed_label(req)} "
                        f"{count}/{req.min_count}"
                    )
            alt_ratio = (
                sum(alt_ratios) / len(alt_ratios) if alt_ratios else 0.0
            )
            if alt_passed:
                any_passed = True
            if alt_ratio > best_ratio:
                best_ratio = alt_ratio
                best_missing = alt_missing
            elif alt_ratio == best_ratio:
                best_missing.extend(alt_missing)
        ratios.append(best_ratio)
        if not any_passed:
            missing.extend(best_missing)

    passed = not missing
    progress = sum(ratios) / len(ratios) if ratios else (1.0 if passed else 0.0)
    return passed, missing, min(1.0, max(0.0, progress))


def evaluate_snapshot(
    snapshot: dict,
) -> tuple[frozenset[str], dict[str, list[str]], dict[str, float]]:
    """Evaluate a milestone_snapshot payload against the quest DAG.

    Returns ``(completed_ids, missing_by_id, progress_by_id)``. Completion
    is check-only (prerequisites gate availability, not completion).
    """
    completed: set[str] = set()
    missing_by_id: dict[str, list[str]] = {}
    progress_by_id: dict[str, float] = {}
    for ms in MILESTONES:
        passed, missing, progress = _evaluate_check(ms.check, snapshot, ms.surface)
        if passed:
            completed.add(ms.id)
            progress_by_id[ms.id] = 1.0
            missing_by_id[ms.id] = []
        else:
            progress_by_id[ms.id] = progress
            missing_by_id[ms.id] = missing
    return frozenset(completed), missing_by_id, progress_by_id


def snapshot_request_args() -> dict:
    """Derive {items, entities, fluids, connected_entities, armed_turrets,
    belt_fed_entities, belt_inserter_fed_entities, surfaces} for the mod
    from the DAG.

    The mod never hardcodes quest names — this keeps milestone_snapshot.lua
    in sync with MILESTONES automatically. #882: ``fluids`` feeds
    ``fluid_production``; ``connected_entities`` / ``armed_turrets`` feed
    ``placed_connected`` / ``placed_armed`` (a requirement's flag picks its
    section, so one entity name never lands in two lists). #866/#870:
    ``belt_fed_entities`` / ``belt_inserter_fed_entities`` feed
    ``placed_to_belt`` / ``placed_from_belt_inserter``.
    """
    items: set[str] = set()
    entities: set[str] = set()
    fluids: set[str] = set()
    connected: set[str] = set()
    armed: set[str] = set()
    belt_fed: set[str] = set()
    belt_ins_fed: set[str] = set()
    surfaces: set[str] = set()
    for ms in MILESTONES:
        surfaces.add(ms.surface)
        for req in (
            *ms.check.produced_all,
            *ms.check.produced_any,
            *ms.check.consumed_all,
        ):
            items.add(req.item)
        for req in (
            *ms.check.fluid_produced_all,
            *ms.check.fluid_produced_any,
        ):
            fluids.add(req.item)
        placed_reqs = [*ms.check.placed_all]
        for alt in ms.check.placed_any:
            placed_reqs.extend(alt)
        for req in placed_reqs:
            if req.belt_fed:
                belt_fed.update(req.entities)
            elif req.belt_inserter_fed:
                belt_ins_fed.update(req.entities)
            elif req.armed:
                armed.update(req.entities)
            elif req.connected:
                connected.update(req.entities)
            else:
                entities.update(req.entities)
    return {
        "items": sorted(items),
        "entities": sorted(entities),
        "fluids": sorted(fluids),
        "connected_entities": sorted(connected),
        "armed_turrets": sorted(armed),
        "belt_fed_entities": sorted(belt_fed),
        "belt_inserter_fed_entities": sorted(belt_ins_fed),
        "surfaces": sorted(surfaces),
    }
