"""Stage an isolated one-shot rear-ramp placement test as a Halo Wars 2 TriggerScript."""

import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
import xml.etree.ElementTree as ET


SCRIPT_NAME = "BroodWalkerRampPlacement.triggerscript"
WALKER = "cov_veh_brood_walker_tech4"
CRAWLER = "cov_veh_brood_crawler"
NULL_ID = "#ffffffff-ffff-ffff-ffff-ffffffffffff"


def identifier(label, script_name=SCRIPT_NAME):
    return f"#{uuid5(NAMESPACE_URL, script_name + '/' + label)}"


def variable(parent, name, kind, value=None, optional=False, *, script_name=SCRIPT_NAME):
    node = ET.SubElement(parent, "TriggerVar", ID=identifier(name, script_name), Type=kind, Name=name,
                         IsNull="true" if optional else "false")
    node.text = value
    return node.attrib["ID"]


def opcode(parent, id_name, kind, signature, nodes, *, script_name=SCRIPT_NAME, invert=False):
    opcode_name, dbid, version = signature
    attributes = {"ID": identifier(id_name, script_name), "Type": opcode_name, "DBID": str(dbid),
                  "Version": str(version), "CommentOut": "false"}
    if kind == "Condition":
        attributes.update(Invert=str(invert).lower(), Async="false", AsyncParameterKey="0")
    node = ET.SubElement(parent, kind, attributes)
    for direction, name, slot, ref, optional in nodes:
        item = ET.SubElement(node, direction, Name=name, SigID=str(slot), Optional=str(optional).lower())
        item.text = ref


def trigger(parent, name, active, conditional, *, script_name=SCRIPT_NAME):
    node = ET.SubElement(parent, "Trigger", ID=identifier(name, script_name), X="0", Y="0", GroupID=NULL_ID,
                         Name=name, Active=str(active).lower(), EvaluateFrequency="0",
                         EvalLimit="1" if conditional else "0",
                         CommentOut="false", ConditionalTrigger=str(conditional).lower(),
                         Minimized="false", TemplateID=NULL_ID)
    conditions = ET.SubElement(ET.SubElement(node, "TriggerConditions"), "And")
    effects = ET.SubElement(node, "TriggerEffectsOnTrue")
    rejected = ET.SubElement(node, "TriggerEffectsOnFalse")
    return conditions, effects, rejected


def placement_probe(distance):
    """Isolate script dispatch from heading, timing, and animation."""
    root = ET.Element("TriggerSystem", Name=SCRIPT_NAME, Type="TriggerScript", Tags="", External="false",
                      attrib={"xmlns:xsd": "http://www.w3.org/2001/XMLSchema",
                              "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance"})
    values = ET.SubElement(root, "TriggerVars")
    outputs = []
    for name, slot, kind in (
        ("ExternPlayer", 1, "Player"), ("ExternPower", 2, "Power"), ("ExternSquad", 3, "Squad"),
        ("ExternSquadList", 7, "SquadList"), ("ExternUnit", 4, "Unit"), ("ExternUnitList", 6, "UnitList"),
        ("ExternCost", 5, "Cost"),
    ):
        ref = variable(values, name, kind, optional=name != "ExternUnit")
        outputs.append(("Output", name, slot, ref, True))
    host = identifier("ExternUnit")
    empty_squad = variable(values, "UnusedSquad", "Squad", optional=True)
    owner = variable(values, "OwningPlayer", "Player")
    position = variable(values, "WalkerPosition", "Vector")
    nearby = variable(values, "NearbyPosition", "Vector")
    offset = variable(values, "OffsetFromFootprint", "Float", str(distance))
    crawler = variable(values, "CrawlerProtoSquad", "ProtoSquad", CRAWLER)
    copied = variable(values, "CrawlerProtoSquadCopy", "ProtoSquad")
    spawned = variable(values, "SpawnedCrawler", "Squad", optional=True)
    next_stage = variable(values, "PlaceCrawlerStage", "Trigger", identifier("PlaceCrawlerStage"))
    triggers = ET.SubElement(root, "Triggers")
    valid, start, reject = trigger(triggers, "StartParityProbe", active=True, conditional=True)
    triggers[-1].set("EvalLimit", "0")
    opcode(valid, "AcceptWalker", "Condition", ("CanRetrieveExternals", 192, 2), outputs)
    opcode(start, "FindOwner", "Effect", ("GetOwner", 193, 2), (
        ("Input", "Unit", 1, host, True), ("Input", "Squad", 2, empty_squad, True),
        ("Output", "Owner", 3, owner, False),
    ))
    opcode(start, "ActivatePlacement", "Effect", ("TriggerActivate", 31, 1), (
        ("Input", "Trigger", 1, next_stage, False),
    ))
    opcode(reject, "NoCaller", "Effect", ("Shutdown", 56, 1), ())
    _, place, _ = trigger(triggers, "PlaceCrawlerStage", active=False, conditional=False)
    opcode(place, "FindWalker", "Effect", ("GetLocation", 189, 2), (
        ("Input", "Unit", 1, host, True), ("Input", "Squad", 2, empty_squad, True),
        ("Output", "OutputLocation", 3, position, False),
    ))
    opcode(place, "ChooseNearbyGround", "Effect", ("LocationAdjust", 59, 3), (
        ("Input", "SourceLoc", 1, position, False), ("Input", "AdjustX", 2, offset, True),
        ("Output", "ResultLoc", 3, nearby, False),
    ))
    opcode(place, "CopyCrawlerTemplate", "Effect", ("CopyProtoSquad", 90, 1), (
        ("Input", "ProtoSquadSource", 1, crawler, False), ("Output", "ProtoSquadCopy", 2, copied, False),
    ))
    opcode(place, "SpawnCrawler", "Effect", ("CreateSquad", 36, 7), (
        ("Input", "ProtoSquad", 1, copied, False), ("Input", "CreateLocation", 2, nearby, False),
        ("Input", "SquadOwner", 3, owner, False), ("Output", "CreatedSquad", 4, spawned, True),
    ))
    opcode(place, "EndProbe", "Effect", ("Shutdown", 56, 1), ())
    return ET.ElementTree(root)


def script(seconds, distance):
    root = ET.Element("TriggerSystem", Name=SCRIPT_NAME, Type="TriggerScript", Tags="", External="false")
    values = ET.SubElement(root, "TriggerVars")
    host = variable(values, "Walker", "Unit", optional=True)
    host_squad = variable(values, "WalkerSquad", "Squad", optional=True)
    owner = variable(values, "OwningPlayer", "Player")
    position = variable(values, "WalkerPosition", "Vector")
    forward = variable(values, "WalkerForward", "Vector")
    rear = variable(values, "RearOffset", "Vector")
    heading = variable(values, "RearDirection", "Vector")
    landing = variable(values, "CrawlerLanding", "Vector")
    spawned = variable(values, "SpawnedCrawler", "Squad")
    crawler = variable(values, "CrawlerProtoSquad", "ProtoSquad", CRAWLER)
    hatch = variable(values, "OpenRearHatch", "AnimType", "Deploy")
    egress = variable(values, "CrawlerRampDescent", "AnimType", "Birth")
    scheduled = variable(values, "ReleaseCrawler", "Trigger", identifier("ReleaseOneCrawler"))
    after = variable(values, "ElapsedReleaseTime", "Time", str(round(seconds * 1000)))
    greater = variable(values, "ReachReleaseTime", "Operator", "GreaterThanOrEqualTo")
    offset = variable(values, "TravelBehindWalker", "Float", str(-distance))
    flip = variable(values, "FaceBehindWalker", "Float", "-1")
    zero = variable(values, "IgnoreVerticalOffset", "Float", "0")
    multiply = variable(values, "UseVectorMultiply", "Bool", "True")
    externals = [
        ("ExternPlayer", 1, "Player"), ("ExternPower", 2, "Power"),
        ("ExternSquadList", 7, "SquadList"),
        ("ExternUnitList", 6, "UnitList"), ("ExternCost", 5, "Cost"),
    ]
    outputs = [("Output", name, slot, variable(values, name, kind, optional=True), True)
               for name, slot, kind in externals]
    outputs.insert(2, ("Output", "ExternSquad", 3, host_squad, True))
    outputs.insert(4, ("Output", "ExternUnit", 4, host, True))

    triggers = ET.SubElement(root, "Triggers")
    can_start, on_start, else_start = trigger(triggers, "StartRamp", active=True, conditional=True)
    opcode(can_start, "GetCaller", "Condition", ("CanRetrieveExternals", 192, 2), outputs)
    opcode(on_start, "FindOwner", "Effect", ("GetOwner", 193, 2), (
        ("Input", "Unit", 1, host, True), ("Input", "Squad", 2, host_squad, True),
        ("Output", "Owner", 3, owner, False),
    ))
    opcode(on_start, "OpenHatch", "Effect", ("PlayAnimation", 22502, 1), (
        ("Input", "Unit", 2, host, True), ("Input", "Squad", 3, host_squad, True),
        ("Input", "AnimType", 4, hatch, False),
    ))
    opcode(on_start, "ScheduleRelease", "Effect", ("TriggerActivate", 31, 1), (
        ("Input", "Trigger", 1, scheduled, False),
    ))
    opcode(else_start, "QuitWithoutWalker", "Effect", ("Shutdown", 56, 1), ())

    delay, release, _ = trigger(triggers, "ReleaseOneCrawler", active=False, conditional=False)
    opcode(delay, "WaitForOpenHatch", "Condition", ("TriggerActiveTime", 7, 1), (
        ("Input", "CompareType", 1, greater, False), ("Input", "CompareTime", 2, after, False),
    ))
    opcode(release, "GetWalkerPosition", "Effect", ("GetLocation", 189, 2), (
        ("Input", "Unit", 1, host, True), ("Input", "Squad", 2, host_squad, True),
        ("Output", "OutputLocation", 3, position, False),
    ))
    opcode(release, "GetWalkerHeading", "Effect", ("GetDirection", 499, 2), (
        ("Input", "Unit", 1, host, True), ("Input", "Squad", 2, host_squad, True),
        ("Output", "Forward", 4, forward, True),
    ))
    for name, scale, result in (("ReverseDirection", flip, heading), ("SizeRearOffset", offset, rear)):
        opcode(release, name, "Effect", ("LocationAdjust", 59, 3), (
            ("Input", "SourceLoc", 1, forward, False), ("Input", "AdjustX", 2, scale, True),
            ("Input", "AdjustY", 4, zero, True), ("Input", "AdjustZ", 5, scale, True),
            ("Input", "UseMultiply", 7, multiply, True), ("Output", "ResultLoc", 3, result, False),
        ))
    opcode(release, "CalculateLanding", "Effect", ("LocationAdjust", 59, 3), (
        ("Input", "SourceLoc", 1, position, False), ("Input", "AdjustVector", 6, rear, True),
        ("Output", "ResultLoc", 3, landing, False),
    ))
    opcode(release, "PlaceCrawler", "Effect", ("CreateSquad", 36, 7), (
        ("Input", "ProtoSquad", 1, crawler, False), ("Input", "CreateLocation", 2, landing, False),
        ("Input", "Facing", 12, heading, True), ("Input", "SquadOwner", 3, owner, False),
        ("Output", "CreatedSquad", 4, spawned, True),
    ))
    opcode(release, "PlayRampDescent", "Effect", ("PlayAnimation", 22502, 1), (
        ("Input", "Squad", 3, spawned, True), ("Input", "AnimType", 4, egress, False),
    ))
    opcode(release, "FinishPlacementTest", "Effect", ("Shutdown", 56, 1), ())
    known = {node.attrib["ID"] for node in root.findall("TriggerVars/TriggerVar")}
    assert all(item.text in known for pattern in (".//Input", ".//Output") for item in root.findall(pattern))
    return ET.ElementTree(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Isolated data directory or native source data directory")
    parser.add_argument("--bind-walker", action="store_true", help="Attach to the Walker in an isolated trial")
    parser.add_argument("--placement-probe", action="store_true", help="Test immediate spawning near a new Walker")
    args = parser.parse_args()
    path = Path.cwd() / "work" / "brood_walker_v4_native_ready.json"
    contract = json.loads(path.read_text(encoding="utf-8"))
    distance = abs(contract["landing_engine_xyz"][2])
    placement = placement_probe(distance) if args.placement_probe else script(contract["release_seconds"], distance)
    directory = args.output / "db" / "triggerscripts"
    directory.mkdir(parents=True, exist_ok=True)
    runtime = directory / f"{SCRIPT_NAME}_runtime"
    ET.indent(placement, space="  ")
    placement.write(runtime, encoding="utf-8", xml_declaration=True)
    if args.bind_walker:
        objects_file = args.output / "db" / "lists" / "all_objects.xml"
        objects = ET.parse(objects_file)
        walker = objects.find(f"Object[@name='{WALKER}']")
        if walker is None:
            raise ValueError(f"Cannot bind the trigger. The isolated data is missing {WALKER}.")
        if not any(field.text == SCRIPT_NAME for field in walker.findall("Ability")):
            ET.SubElement(walker, "Ability").text = SCRIPT_NAME
        objects.write(objects_file, encoding="utf-8", xml_declaration=True)
    print(runtime)


if __name__ == "__main__":
    main()
