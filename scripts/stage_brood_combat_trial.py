"""Stage a Brood Walker combat candidate on the matched Skirmish baseline."""

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import CRAWLER, WALKER, add_state, find, put


MUZZLE = "Socket_Brood_Volley"
VOLLEY = "BroodVolley"
ATTACK = "BroodVolleyAttackAction"
HULL_DPS = "125"
MOUNT_DPS = "225"
ENGAGEMENT_RANGE = "55"
BEAM_COOLDOWN = "0.35"
PROWLER_WEAPONS = {"ShadeTurret", "Artillery", "ShadeTurretSiphon", "ArtillerySiphon"}


def write(tree, file):
    ET.indent(tree, space="  ")
    tree.write(file, encoding="utf-8", xml_declaration=True)


def tune_beam(weapon, damage):
    for name, value in {
        "DamagePerSecond": damage, "MaxRange": ENGAGEMENT_RANGE,
        "PostAttackCooldownMin": BEAM_COOLDOWN, "PostAttackCooldownMax": BEAM_COOLDOWN,
    }.items():
        put(weapon, name, value)
    find(weapon, "TargetPriority[@type='Aircraft']").text = "11"
    ET.SubElement(weapon, "TargetPriority", type="Flying").text = "11"


def stage_walker(data):
    objects = data / "db/lists/all_objects.xml"
    tree = ET.parse(objects)
    walker = find(tree, f"Object[@name='{WALKER}']")
    for name, value in {
        "Hitpoints": "48000",
        "Velocity": "6.5",
        "Acceleration": "8",
        "AttackGradeDPS": HULL_DPS,
    }.items():
        put(walker, name, value)
    ET.SubElement(walker, "Hardpoint", name="BroodGun", autocenter="true", yawrate="180",
                  yawmaxangle="180", pitchrate="180", pitchmaxangle="90",
                  yawattachment=MUZZLE, pitchattachment=MUZZLE)
    write(tree, objects)

    tactics = data / "db/tactics" / find(walker, "Tactics").text
    tree = ET.parse(tactics)
    root = tree.getroot()
    crawler = ET.parse(data / "db/tactics" / f"{CRAWLER}.tactics")
    volley = deepcopy(find(crawler, "Weapon[Name='FocusBeam']"))
    tune_beam(volley, HULL_DPS)
    for name, value in {
        "Name": VOLLEY, "Hardpoint": "BroodGun", "WeaponType": "MediumArms",
    }.items():
        put(volley, name, value)

    unused_actions = {action.findtext("Name") for action in root.findall("Action")
                      if action.findtext("Weapon") in PROWLER_WEAPONS}
    for action in root.findall("Action"):
        if action.findtext("Name") in unused_actions:
            root.remove(action)
    for weapon in root.findall("Weapon"):
        if weapon.findtext("Name") in PROWLER_WEAPONS:
            root.remove(weapon)
    tactic = find(root, "Tactic")
    for entry in list(tactic):
        if entry.findtext("Action") in unused_actions or entry.text in unused_actions:
            tactic.remove(entry)
    root.insert(0, volley)
    action = ET.Element("Action")
    for name, value in {
        "Name": ATTACK, "ActionType": "RangedAttack", "Anim": "Attack", "Weapon": VOLLEY,
        "CanOrientOwner": "false",
    }.items():
        put(action, name, value)
    for flag in ("DontCheckOrientTolerance", "FullBodyAttackAnim", "LoopAttackAnim"):
        ET.SubElement(action, flag)
    donor = find(crawler, "Action[Name='FocusBeamAttackAction']")
    for field in ("Beam", "Duration", "PersistBetweenOpps"):
        action.append(deepcopy(find(donor, field)))
    root.insert(list(root).index(tactic), action)
    rule = ET.SubElement(tactic, "TargetRule")
    for name, value in {"Relation": "Enemy", "Action": ATTACK, "SquadMode": "Normal"}.items():
        put(rule, name, value)
    write(tree, tactics)


def stage_crawler(data):
    tactics = data / "db/tactics" / f"{CRAWLER}.tactics"
    tree = ET.parse(tactics)
    root = tree.getroot()
    # While docked there is one visible muzzle. Keep the existing free crawler
    # attacks, including their secondary beam and original cadence.
    for stem in ("CoverFocusBeam", "CoverFocusBeamUpgrade"):
        tune_beam(find(root, f"Weapon[Name='{stem}']"), MOUNT_DPS)
        action = find(root, f"Action[Name='{stem}AttackAction']")
        action.remove(find(action, "SlaveAttackAction"))
        root.remove(find(root, f"Weapon[Name='{stem}2']"))
        root.remove(find(root, f"Action[Name='{stem}2AttackAction']"))
    write(tree, tactics)


def stage_visual(data, native):
    models = data / "modded/tech4"
    for file in ("brood_walker.ugx", "walker_idle.uax", "walker_walk.uax", "walker_deploy.uax"):
        shutil.copy2(native / file, models / file)
    # The existing oxide materials and every clamp/garage animation stay bound.
    visual = models / "brood_walker.vis"
    tree = ET.parse(visual)
    model = find(tree, "model[@name='Default']")
    ET.SubElement(find(model, "component"), "point", pointType="Launch", bone=MUZZLE, pointData="Metal")
    add_state(tree.getroot(), "Attack", "Idle")
    asset = find(model, "anim[@type='Attack']/asset")
    ET.SubElement(asset, "tag", type="Attack", start="0", end="1", position_type="Time",
                  position="0.1", tobone=MUZZLE, checkvisible="false")
    write(tree, visual)


def stage_guardian_test(data):
    objects = data / "db/lists/all_objects.xml"
    tree = ET.parse(objects)
    walker = find(tree, f"Object[@name='{WALKER}']")
    put(walker, "SelectType", "Command")
    write(tree, objects)

    leaders = data / "db/lists/leaders.xml"
    tree = ET.parse(leaders)
    decimus = find(tree, "Leader[@Name='Decimus']")
    walker_start = find(decimus, f"StartingSquad[.='{WALKER}']")
    walker_start.set("Offset", "145,0,60")
    for squad in decimus.findall("StartingSquad"):
        if squad is not walker_start:
            decimus.remove(squad)
    starts = (
        ("cov_inf_generic_grunt", "125,0,43"),
        (CRAWLER, "130,0,56"),
        (CRAWLER, "133,0,68"),
        (CRAWLER, "144,0,75"),
    )
    for name, offset in starts:
        ET.SubElement(decimus, "StartingSquad", FlyIn="false", Offset=offset).text = name
    write(tree, leaders)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Source folder from the matched Skirmish baseline")
    parser.add_argument("destination", type=Path, help="New source folder for the candidate")
    parser.add_argument("native", type=Path, help="Exported Walker rig with its combat muzzle")
    parser.add_argument("--guardian-test", action="store_true",
                        help="Use the Decimus test setup near Bedrock's power-node guards")
    args = parser.parse_args()
    shutil.copytree(args.baseline, args.destination)
    data = args.destination / "data"
    stage_walker(data)
    stage_crawler(data)
    stage_visual(data, args.native)
    if args.guardian_test:
        stage_guardian_test(data)
    print(args.destination.resolve())


if __name__ == "__main__":
    main()
