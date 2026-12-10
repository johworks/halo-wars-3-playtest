"""Replace the v0.1.0 Skitterer flag queue with timed Brood Walker spawning."""

import argparse
from functools import partial
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import CRAWLER, WALKER, find
from stage_brood_guardian_fire import save
from stage_brood_order_controls import REAR_CONTROLS
import stage_brood_ramp_trigger as ramp


SCRIPT_NAME = "broodwalkertimedspawns.triggerscript"
SPAWN_INTERVAL_MS = 20_000
PLAYER_CAP = 6
SPAWN_OFFSET_X = 10


def spawn_script():
    identifier = partial(ramp.identifier, script_name=SCRIPT_NAME)
    variable = partial(ramp.variable, script_name=SCRIPT_NAME)
    opcode = partial(ramp.opcode, script_name=SCRIPT_NAME)
    trigger = partial(ramp.trigger, script_name=SCRIPT_NAME)
    root = ET.Element("TriggerSystem", Name=SCRIPT_NAME, Type="TriggerScript", Tags="", External="false")
    values = ET.SubElement(root, "TriggerVars")
    externals = []
    for name, slot, kind in (
        ("ExternPlayer", 1, "Player"), ("ExternPower", 2, "Power"), ("ExternSquad", 3, "Squad"),
        ("ExternSquadList", 7, "SquadList"), ("ExternUnit", 4, "Unit"),
        ("ExternUnitList", 6, "UnitList"), ("ExternCost", 5, "Cost"),
    ):
        ref = variable(values, name, kind, optional=name != "ExternUnit")
        externals.append(("Output", name, slot, ref, True))

    walker = identifier("ExternUnit")
    no_squad = variable(values, "NoSquad", "Squad", optional=True)
    owner = variable(values, "WalkerOwner", "Player")
    crawler = variable(values, "SkittererPrototype", "ProtoSquad", CRAWLER)
    crawler_copy = variable(values, "SkittererSpawnTemplate", "ProtoSquad")
    created = variable(values, "SpawnedSkitterer", "Squad", optional=True)
    living_count = variable(values, "LivingSkitterers", "Integer")
    cap = variable(values, "PlayerCap", "Integer", str(PLAYER_CAP))
    less_than = variable(values, "BelowCap", "Operator", "LessThan")
    wait_time = variable(values, "SpawnInterval", "Time", str(SPAWN_INTERVAL_MS))
    greater_than = variable(values, "Elapsed", "Operator", "GreaterThanOrEqualTo")
    position = variable(values, "WalkerLocation", "Vector")
    nearby = variable(values, "SpawnLocation", "Vector")
    offset = variable(values, "ClearanceFromWalker", "Float", str(SPAWN_OFFSET_X))
    wait = variable(values, "WaitTrigger", "Trigger", identifier("WaitForSpawnInterval"))
    spawn = variable(values, "SpawnTrigger", "Trigger", identifier("SpawnIfBelowCap"))
    spawn_empty = variable(values, "SpawnEmptyTrigger", "Trigger", identifier("SpawnIfNoSkitterers"))
    shutdown = variable(values, "ShutdownTrigger", "Trigger", identifier("StopWhenWalkerDies"))

    triggers = ET.SubElement(root, "Triggers")
    caller, start, inactive = trigger(triggers, "Start", active=True, conditional=True)
    opcode(caller, "RetrieveWalker", "Condition", ("CanRetrieveExternals", 192, 2), externals)
    opcode(start, "CopySkittererTemplate", "Effect", ("CopyProtoSquad", 90, 1), (
        ("Input", "ProtoSquadSource", 1, crawler, False), ("Output", "ProtoSquadCopy", 2, crawler_copy, False),
    ))
    opcode(start, "StartTimer", "Effect", ("TriggerActivate", 31, 1),
           (("Input", "Trigger", 1, wait, False),))
    opcode(start, "WatchWalker", "Effect", ("TriggerActivate", 31, 1),
           (("Input", "Trigger", 1, shutdown, False),))
    opcode(inactive, "NoWalker", "Effect", ("Shutdown", 56, 1), ())

    dead, end, _ = trigger(triggers, "StopWhenWalkerDies", active=False, conditional=False)
    opcode(dead, "CheckWalkerDeath", "Condition", ("IsDead", 81, 3),
           (("Input", "TestUnit", 3, walker, True),))
    opcode(end, "StopProduction", "Effect", ("Shutdown", 56, 1), ())

    delay, elapsed, _ = trigger(triggers, "WaitForSpawnInterval", active=False, conditional=False)
    opcode(delay, "CheckInterval", "Condition", ("TriggerActiveTime", 7, 1), (
        ("Input", "CompareType", 1, greater_than, False), ("Input", "CompareTime", 2, wait_time, False),
    ))
    opcode(elapsed, "FindOwner", "Effect", ("GetOwner", 193, 2), (
        ("Input", "Unit", 1, walker, True), ("Input", "Squad", 2, no_squad, True),
        ("Output", "Owner", 3, owner, False),
    ))
    opcode(elapsed, "CheckProductionCap", "Effect", ("TriggerActivate", 31, 1),
           (("Input", "Trigger", 1, spawn, False),))

    can_spawn, produce, skip = trigger(triggers, "SpawnIfBelowCap", active=False, conditional=True)
    triggers[-1].set("EvalLimit", "0")
    query = (
        ("Input", "FilterPlayer", 3, owner, True), ("Input", "FilterProtoSquad", 6, crawler, True),
        ("Output", "FoundSquadCount", 7, living_count, True),
    )
    opcode(can_spawn, "CountLivingSkitterers", "Condition", ("CanGetSquads", 4, 9), query)
    opcode(can_spawn, "CheckLivingCount", "Condition", ("CompareInteger", 14, 1), (
        ("Input", "FirstInteger", 1, living_count, False), ("Input", "CompareType", 2, less_than, False),
        ("Input", "SecondInteger", 3, cap, False),
    ))
    # CanGetSquads can return false when none match. Check that case separately.
    opcode(skip, "CheckForNoSkitterers", "Effect", ("TriggerActivate", 31, 1),
           (("Input", "Trigger", 1, spawn_empty, False),))
    empty, produce_first, at_cap = trigger(triggers, "SpawnIfNoSkitterers", active=False, conditional=True)
    triggers[-1].set("EvalLimit", "0")
    opcode(empty, "CheckEmptyArmy", "Condition", ("CanGetSquads", 4, 9), query, invert=True)

    # Query and create in the same trigger so another Walker can count the newly spawned squad.
    for effects, suffix in ((produce, "BelowCap"), (produce_first, "FromEmpty")):
        opcode(effects, f"ReadWalkerLocation{suffix}", "Effect", ("GetLocation", 189, 2), (
            ("Input", "Unit", 1, walker, True), ("Input", "Squad", 2, no_squad, True),
            ("Output", "OutputLocation", 3, position, False),
        ))
        opcode(effects, f"OffsetFromHull{suffix}", "Effect", ("LocationAdjust", 59, 3), (
            ("Input", "SourceLoc", 1, position, False), ("Input", "AdjustX", 2, offset, True),
            ("Output", "ResultLoc", 3, nearby, False),
        ))
        opcode(effects, f"CreateSkitterer{suffix}", "Effect", ("CreateSquad", 36, 7), (
            ("Input", "ProtoSquad", 1, crawler_copy, False), ("Input", "CreateLocation", 2, nearby, False),
            ("Input", "SquadOwner", 3, owner, False), ("Output", "CreatedSquad", 4, created, True),
        ))
        opcode(effects, f"RestartTimer{suffix}", "Effect", ("TriggerActivate", 31, 1),
               (("Input", "Trigger", 1, wait, False),))
    opcode(at_cap, "RestartTimerAtCap", "Effect", ("TriggerActivate", 31, 1),
           (("Input", "Trigger", 1, wait, False),))
    return root


def stage(baseline, destination):
    shutil.copytree(baseline, destination)
    db = destination / "data/db"
    objects_path = db / "lists/all_objects.xml"
    objects = ET.parse(objects_path)
    root = objects.getroot()
    walker = find(root, f"Object[@name='{WALKER}']")
    children = find(walker, "ChildObjects")
    children.remove(find(children, f"Object[.='{REAR_CONTROLS}']"))
    if not len(children):
        walker.remove(children)
    root.remove(find(root, f"Object[@name='{REAR_CONTROLS}']"))
    for obj in root.findall(f"Object/Command[@Type='TrainSquad'][.='{CRAWLER}']/.."):
        for command in obj.findall(f"Command[@Type='TrainSquad'][.='{CRAWLER}']"):
            obj.remove(command)
    ET.SubElement(walker, "Ability").text = SCRIPT_NAME
    save(objects, objects_path)

    techs_path = db / "lists/techs.xml"
    techs = ET.parse(techs_path)
    effects = find(techs, "Tech[@name='cov_basic']/Effects")
    effects.remove(find(effects, f"Effect[@subtype='CommandEnable'][@CommandData='{CRAWLER}']"))
    save(techs, techs_path)

    scripts = db / "triggerscripts"
    scripts.mkdir(exist_ok=True)
    runtime = spawn_script()
    save(ET.ElementTree(runtime), scripts / f"{SCRIPT_NAME}_runtime")

    authored = ET.Element("TriggerSystem")
    editor = ET.SubElement(authored, "EditorData", ID=ramp.identifier("EditorData", SCRIPT_NAME))
    ET.SubElement(editor, "TriggerMappings")
    ui = ET.SubElement(editor, "UIData")
    ET.SubElement(ui, "NoteNodes")
    ET.SubElement(ui, "Groups")
    editor.append(runtime)
    save(ET.ElementTree(authored), scripts / SCRIPT_NAME)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Expanded v0.1.0 playtest package")
    parser.add_argument("destination", type=Path, help="New staged package directory")
    args = parser.parse_args()
    stage(args.baseline, args.destination)
