"""Give the movable Brood Walker a rear-facing crawler production queue."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET


WALKER = "cov_veh_brood_walker_tech4"
CRAWLER = "cov_veh_brood_crawler"
LANDING_SOCKET = "Socket_Crawler_Landing"
TRAINER_CONTROL = "cov_bldg_brood_walker_trainer_control"
DEBUG_FOUNDRIES = {"cov_bldg_heavyfactory_01", "cov_bldg_heavyfactory_01_mp"}


def find(element, path):
    result = element.find(path)
    if result is None:
        raise ValueError(f"{element.tag} is missing {path}")
    return result


def put(element, tag, value):
    field = element.find(tag)
    if field is None:
        field = ET.SubElement(element, tag)
    field.text = value
    return field


def add_state(visual, name, source):
    model = find(visual, "model[@name='Default']")
    if model.find(f"anim[@type='{name}']") is not None:
        return
    clip = deepcopy(find(model, f"anim[@type='{source}']"))
    clip.set("type", name)
    clip.set("tweenTime", "0")
    for tag in clip.findall("asset/tag"):
        find(clip, "asset").remove(tag)
    model.append(clip)


def stage(data, anchor):
    lists = data / "db" / "lists"
    objects_file = lists / "all_objects.xml"
    objects = ET.parse(objects_file)
    walker = find(objects, f"Object[@name='{WALKER}']")
    # The stock Lich production object and Flood garage provide these native
    # delivery controls. The Walker keeps its Squad class and land mover.
    put(walker, "TrainerType", "0")
    put(walker, "SelectType", "Command")
    put(walker, "ExitFromDirection", "2")
    if find(walker, "Tactics").text != "cov_veh_prowler_01_mp.tactics":
        raise ValueError("Stage on the quiet Walker prototype with the combat spawner disabled")
    if walker.find("Garage") is not None or walker.find("Command[@Position='8']") is not None:
        raise ValueError("The diagnostic Walker already has a trainer")
    ET.SubElement(walker, "Garage", SpawnOffset=f"0,0,{anchor:g}", ExitOffset=f"0,0,{anchor - 2.5:g}")
    ET.SubElement(walker, "Command", Type="TrainSquad", Position="8").text = CRAWLER
    ET.SubElement(walker, "Flag").text = "Build"
    for ability in walker.findall("Ability"):
        if ability.text == "BroodWalkerRampPlacement.triggerscript":
            walker.remove(ability)
    for foundry in (obj for obj in objects.findall("Object") if obj.get("name") in DEBUG_FOUNDRIES):
        for cmd in foundry.findall(f"Command[.='{CRAWLER}']"):
            foundry.remove(cmd)
    objects.write(objects_file, encoding="utf-8", xml_declaration=True)

    squads_file = lists / "all_squads.xml"
    squads = ET.parse(squads_file)
    crawler = find(squads, f"Squad[@name='{CRAWLER}']")
    put(crawler, "Birth", "IncomingAnim")
    put(crawler, "BirthBone", LANDING_SOCKET)
    put(crawler, "BirthTrainerAnimation", "Birth")
    squads.write(squads_file, encoding="utf-8", xml_declaration=True)

    tech_file = lists / "techs.xml"
    tech = ET.parse(tech_file)
    effects = find(tech, "Tech[@name='cov_basic']/Effects")
    enable = find(effects, f"Effect[@subtype='CommandEnable'][@CommandData='{CRAWLER}']")
    for target in enable.findall("Target"):
        enable.remove(target)
    ET.SubElement(enable, "Target", type="ProtoUnit").text = WALKER
    tech.write(tech_file, encoding="utf-8", xml_declaration=True)

    visuals = data / "modded" / "tech4"
    walker_vis = visuals / "brood_walker.vis"
    walker_xml = ET.parse(walker_vis)
    for state in ("Birth", "Train", "TrainVehicle"):
        add_state(walker_xml, state, "Deploy")
    walker_xml.write(walker_vis, encoding="utf-8", xml_declaration=True)
    crawler_vis = visuals / "brood_crawler.vis"
    crawler_xml = ET.parse(crawler_vis)
    add_state(crawler_xml, "Train", "Incoming")
    crawler_xml.write(crawler_vis, encoding="utf-8", xml_declaration=True)

    loose_probe = data / "db" / "triggerscripts" / "BroodWalkerRampPlacement.triggerscript_runtime"
    loose_probe.unlink(missing_ok=True)


def add_quick_start(data, stock_leaders):
    leaders_file = data / "db" / "lists" / "leaders.xml"
    leaders = ET.parse(leaders_file if leaders_file.exists() else stock_leaders)
    decimus = find(leaders, "Leader[@Name='Decimus']")
    if decimus.find(f"StartingSquad[.='{WALKER}']") is not None:
        raise ValueError("The quick-start Walker is already present")
    ET.SubElement(decimus, "StartingSquad", FlyIn="false", Offset="40,0,28").text = WALKER
    leaders.write(leaders_file, encoding="utf-8", xml_declaration=True)


def add_stationary_control(data):
    lists = data / "db" / "lists"
    objects_file = lists / "all_objects.xml"
    objects = ET.parse(objects_file)
    walker = find(objects, f"Object[@name='{WALKER}']")
    control = deepcopy(find(objects, "Object[@name='cov_bldg_lichspawner_01']"))
    control.set("name", TRAINER_CONTROL)
    control.set("dbid", "8845770717370247811")
    put(control, "Visual", find(walker, "Visual").text)
    put(control, "DisplayNameID", "25300")
    put(control, "ExitFromDirection", find(walker, "ExitFromDirection").text)
    for tag in ("Command", "Garage", "Hardpoint", "Lifespan", "Sound"):
        for field in control.findall(tag):
            control.remove(field)
    control.append(deepcopy(find(walker, "Garage")))
    control.append(deepcopy(find(walker, "Command[@Type='TrainSquad']")))
    find(control, "ChildObjects/Object[@Type='Rally']").set("Offset", "0,0,-20")
    objects.getroot().append(control)
    objects.write(objects_file, encoding="utf-8", xml_declaration=True)

    tech_file = lists / "techs.xml"
    tech = ET.parse(tech_file)
    enable = find(tech, f"Tech[@name='cov_basic']/Effects/Effect[@subtype='CommandEnable'][@CommandData='{CRAWLER}']")
    ET.SubElement(enable, "Target", type="ProtoUnit").text = TRAINER_CONTROL
    tech.write(tech_file, encoding="utf-8", xml_declaration=True)

    leaders_file = lists / "leaders.xml"
    leaders = ET.parse(leaders_file)
    decimus = find(leaders, "Leader[@Name='Decimus']")
    starting_hq = find(decimus, "StartingUnit")
    site = ET.Element("StartingUnit", Offset="40,0,-28")
    site.text = TRAINER_CONTROL
    decimus.insert(list(decimus).index(starting_hq) + 1, site)
    leaders.write(leaders_file, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Source directory of the dark oxide placement trial")
    parser.add_argument("destination", type=Path, help="New, isolated source directory")
    parser.add_argument("--quick-start", type=Path, metavar="LEADERS_XML",
                        help="Place one test Walker in Decimus's starting army")
    parser.add_argument("--stationary-control", action="store_true",
                        help="Add a stock-class garage alongside the moving trainer")
    args = parser.parse_args()
    if args.stationary_control and not args.quick_start:
        parser.error("--stationary-control requires --quick-start")
    manifest = json.loads(Path("work/brood_walker_v4_oxide_fixed_ready.json").read_text())
    anchor = manifest["landing_engine_xyz"][2]
    shutil.copytree(args.baseline, args.destination)
    stage(args.destination / "data", anchor)
    if args.quick_start:
        add_quick_start(args.destination / "data", args.quick_start)
    if args.stationary_control:
        add_stationary_control(args.destination / "data")
    print(args.destination.resolve())


if __name__ == "__main__":
    main()
