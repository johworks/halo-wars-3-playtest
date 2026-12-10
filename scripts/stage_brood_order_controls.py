"""Give the Walker normal combat selection and a separate native command menu."""

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import CRAWLER, WALKER, find, put
from stage_brood_guardian_fire import save


HULL_WEAPON = "BroodVolley"
HULL_ATTACK = "BroodVolleyAttackAction"
NEUTRAL_ATTACK = "BroodVolleyOrderedAttackAction"
REAR_CONTROLS = "cov_obj_brood_rear_controls"
TRAINER_DRONE = "cov_air_healdrone_01"


def remove_capture_override(data):
    path = data / "db/tactics" / f"{CRAWLER}.tactics"
    tree = ET.parse(path)
    root = tree.getroot()
    root.remove(find(root, "Action[Name='Capture']"))
    tactic = find(root, "Tactic")
    for rule in tactic.findall("TargetRule[Action='Capture']"):
        tactic.remove(rule)
    save(tree, path)

    path = data / "modded/tech4/brood_crawler.vis"
    tree = ET.parse(path)
    model = find(tree, "model[@name='Default']")
    model.remove(find(model, "anim[@type='Capture']"))
    save(tree, path)


def stage_unit_controls(data, keep_garrison_icon):
    path = data / "db/lists/all_objects.xml"
    tree = ET.parse(path)
    walker = find(tree, f"Object[@name='{WALKER}']")
    put(walker, "SelectType", "Unit")
    # The campaign Pelican uses this native ability to open the unit's command
    # menu on the ability key. Keep the existing TrainSquad and garage.
    put(walker, "AbilityCommand", "cpgnUnload")
    save(tree, path)

    if not keep_garrison_icon:
        path = data / "db/lists/all_squads.xml"
        tree = ET.parse(path)
        walker = find(tree, f"Squad[@name='{WALKER}']")
        walker.remove(find(walker, "ActiveAbilityType"))
        save(tree, path)


def stage_light_hull_attack(data):
    path = data / "db/tactics" / f"{WALKER.removesuffix('_tech4')}.tactics"
    tree = ET.parse(path)
    root = tree.getroot()
    weapon = find(root, f"Weapon[Name='{HULL_WEAPON}']")
    weapon.remove(find(weapon, "Projectile"))
    weapon.remove(find(weapon, "MaxVelocityLead"))
    put(weapon, "AttackRate", "0.5")
    put(weapon, "DamagePerSecond", "35")
    put(weapon, "Accuracy", "1")
    put(weapon, "MaxDeviation", "0")
    ET.SubElement(weapon, "UseDPSasDPA")
    hitbox = ET.SubElement(ET.SubElement(weapon, "AOEData"), "Hitbox")
    for tag, value in {
        "Type": "Circle", "Radius": "2", "DamageRatio": "100",
        "Origin": "Target", "FriendlyFire": "false",
    }.items():
        put(hitbox, tag, value)

    attack = find(root, f"Action[Name='{HULL_ATTACK}']")
    for field in ("Beam", "Duration", "PersistBetweenOpps", "LoopAttackAnim"):
        attack.remove(find(attack, field))
    ordered = deepcopy(attack)
    put(ordered, "Name", NEUTRAL_ATTACK)
    put(ordered, "RestrictedAutoTarget", "true")
    tactic = find(root, "Tactic")
    root.insert(list(root).index(tactic), ordered)
    for relation in ("Neutral", None, "Enemy"):
        rule = ET.SubElement(tactic, "TargetRule")
        if relation:
            put(rule, "Relation", relation)
        else:
            ET.SubElement(rule, "GaiaOwned")
        if relation != "Enemy":
            put(rule, "TargetType", "Flying")
        put(rule, "Action", HULL_ATTACK if relation == "Enemy" else NEUTRAL_ATTACK)
        put(rule, "SquadMode", "Normal")
    save(tree, path)


def stage_separate_queue(data, mobile):
    """Put the native trainer on a separately selectable rear control."""
    path = data / "db/lists/all_objects.xml"
    tree = ET.parse(path)
    root = tree.getroot()
    walker = find(root, f"Object[@name='{WALKER}']")
    put(walker, "AbilityCommand", "UnscApcUnload")
    if not mobile:
        child = ET.SubElement(ET.SubElement(walker, "ChildObjects"), "Object",
                              Offset="-2.7,0,-9.5", Rotation="0")
        child.text = REAR_CONTROLS
    marker = ET.SubElement(root, "Object", name=REAR_CONTROLS, dbid="10902769527095652633")
    for name, value in {
        "ObjectClass": "Building",
        "Visual": find(root, "Object[@name='sys_marker_rally_cov']/Visual").text,
        "DisplayNameID": "25300",
        "Hitpoints": "1",
        "LOS": "0",
        "SelectType": "Command",
        "PickRadius": "2",
        "PickOffset": "0.738",
        "PickPriority": "Building",
        "SelectedRadiusX": "1.25",
        "SelectedRadiusZ": "1.25",
        "ObstructionRadiusX": "0",
        "ObstructionRadiusY": "0",
        "ObstructionRadiusZ": "0",
        "TrainerType": "0",
        "ExitFromDirection": "2",
    }.items():
        put(marker, name, value)
    for flag in ("Build", "NoTieToGround", "VisibleForTeamOnly", "DontAutoAttackMe",
                 "Invulnerable", "NonCollideable", "NonSolid", "NoCorpse"):
        ET.SubElement(marker, "Flag").text = flag
    if mobile:
        drone = find(root, f"Object[@name='{TRAINER_DRONE}']")
        marker.set("parent_element", TRAINER_DRONE)
        for field, value in {
            "ObjectClass": "Squad", "FlightLevel": "3",
            "PickRadius": "4", "PickOffset": "0", "PickPriority": "Building",
        }.items():
            put(marker, field, value)
        ET.SubElement(marker, "Flag").text = "OverrideSelectable"
        # Inherit the stock Drone movement and visuals but not its healing tactics.
        tactic_path = "cov_obj_brood_rear_controls.tactics"
        drone_tactics = ET.Element("TacticData")
        follow = ET.SubElement(drone_tactics, "Action")
        put(follow, "Name", "ActionDrone")
        put(follow, "ActionType", "Drone")
        put(follow, "Vivacity", "1")
        ET.SubElement(ET.SubElement(drone_tactics, "Tactic"), "PersistentAction").text = "ActionDrone"
        save(ET.ElementTree(drone_tactics), data / "db/tactics" / tactic_path)
        put(marker, "Tactics", tactic_path)
        put(marker, "Visual", find(drone, "Visual").text)
        ET.SubElement(marker, "Garage", SpawnOffset="0,-3,-8", ExitOffset="0,-3,-11")
    else:
        ET.SubElement(marker, "Garage", SpawnOffset="2.7,0,-3.83", ExitOffset="2.7,0,-6.33")
    command = find(walker, "Command[@Type='TrainSquad']")
    marker.append(deepcopy(command))
    for field in ("TrainerType", "Garage", "Command[@Type='TrainSquad']", "Flag[.='Build']"):
        walker.remove(find(walker, field))
    save(tree, path)

    path = data / "db/lists/techs.xml"
    tree = ET.parse(path)
    enable = find(tree, f"Tech[@name='cov_basic']/Effects/Effect[@subtype='CommandEnable'][@CommandData='{CRAWLER}']")
    target = find(enable, f"Target[.='{WALKER}']")
    target.text = REAR_CONTROLS
    save(tree, path)

    path = data / "db/lists/all_squads.xml"
    tree = ET.parse(path)
    crawler = find(tree, f"Squad[@name='{CRAWLER}']")
    # The rear control has no bones. Its garage supplies the birth position.
    for key in ("BirthBone", "BirthTrainerAnimation"):
        crawler.remove(find(crawler, key))
    if mobile:
        marker_squad = ET.SubElement(tree.getroot(), "Squad", name=REAR_CONTROLS,
                                     dbid="10902769527095652633")
        put(marker_squad, "SquadType", "Drone")
        put(marker_squad, "AvoidanceMass", "None")
        put(marker_squad, "DisplayNameID", "25300")
        ET.SubElement(marker_squad, "Pop", Type="Unit").text = "0"
        ET.SubElement(ET.SubElement(marker_squad, "Units"), "Unit",
                      count="1", role="normal").text = REAR_CONTROLS
    save(tree, path)

    if mobile:
        stage_trainer_drone_action(data)


def stage_trainer_drone_action(data):
    path = data / "db/tactics" / f"{WALKER.removesuffix('_tech4')}.tactics"
    tree = ET.parse(path)
    root = tree.getroot()
    tactic = find(root, "Tactic")
    drone_tactics = ET.parse(data / "db/tactics/cov_inf_mortarwarlord_01_mp.tactics")
    spawn = deepcopy(find(drone_tactics.getroot(), "Action[Name='SpawnDrone']"))
    put(spawn, "SquadType", REAR_CONTROLS)
    root.insert(list(root).index(tactic), spawn)
    ET.SubElement(tactic, "PersistentAction").text = "SpawnDrone"
    save(tree, path)


def stage_guardian_pick_probe(data):
    path = data / "db/lists/all_objects.xml"
    tree = ET.parse(path)
    root = tree.getroot()
    for name in ("pow_for_lurebeacon_01", "pow_for_rmlurebeacon_01",
                 "neutralfor_sentinel_01", "neutralfor_rm_sentinel_01"):
        guardian = find(root, f"Object[@name='{name}']")
        put(guardian, "PickRadius", "5")
    save(tree, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Verified direct-damage trial's source folder")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--keep-garrison-icon", action="store_true",
                        help="Keep the prototype's Garrison icon for the ability dispatch comparison")
    queue = parser.add_mutually_exclusive_group()
    queue.add_argument("--separate-queue", action="store_true",
                       help="Use a separate selectable rear trainer for production")
    queue.add_argument("--mobile-queue", action="store_true",
                       help="Use a separate trainer that follows as a native drone")
    parser.add_argument("--guardian-pick-probe", action="store_true",
                        help="Widen the click area of neutral Sentinels for a timing trial")
    args = parser.parse_args()
    shutil.copytree(args.baseline, args.destination)
    data = args.destination / "data"
    remove_capture_override(data)
    separate_queue = args.separate_queue or args.mobile_queue
    stage_unit_controls(data, args.keep_garrison_icon or separate_queue)
    stage_light_hull_attack(data)
    if separate_queue:
        stage_separate_queue(data, args.mobile_queue)
    if args.guardian_pick_probe:
        stage_guardian_pick_probe(data)


if __name__ == "__main__":
    main()
