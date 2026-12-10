"""Stage a roof-only anti-air trial with the original mount and crawler queue."""

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import CRAWLER, WALKER, add_state, find, put


MOUNT_WEAPON = "MountedInterceptor"
MOUNT_ACTION = "MountedInterceptorAttackAction"
ANIMATION = "MountedInterceptorAttack"
TRACKED_PROJECTILE = "fx_proj_brood_interceptor"


def save(tree, path):
    ET.indent(tree, space="  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def stage_mounted_fire(data, reaver_path):
    tactics_path = data / "db/tactics" / f"{CRAWLER}.tactics"
    tree = ET.parse(tactics_path)
    root = tree.getroot()
    reaver = ET.parse(reaver_path)
    weapon = deepcopy(find(reaver, "Weapon[Name='RocketLauncher_Right']"))
    for key, value in {
        "Name": MOUNT_WEAPON, "DamagePerSecond": "225", "Hardpoint": "CoverGun", "MaxRange": "55",
    }.items():
        put(weapon, key, value)
    root.insert(0, weapon)

    action = ET.Element("Action")
    for key, value in {
        "Name": MOUNT_ACTION, "ActionType": "RangedAttack", "Weapon": MOUNT_WEAPON,
        "Anim": ANIMATION, "CanOrientOwner": "false",
    }.items():
        put(action, key, value)
    ET.SubElement(action, "FullBodyAttackAnim")
    ET.SubElement(action, "DontCheckOrientTolerance")

    tactic = find(root, "Tactic")
    root.insert(list(root).index(tactic), action)
    normal_cover = find(tactic, "TargetRule[Action='CoverFocusBeamAttackAction'][Relation='Enemy']")
    for relation in ("Enemy", "Neutral", None):
        rule = ET.Element("TargetRule")
        if relation:
            put(rule, "Relation", relation)
        else:
            ET.SubElement(rule, "GaiaOwned")
        put(rule, "TargetType", "Flying")
        put(rule, "Action", MOUNT_ACTION)
        put(rule, "SquadMode", "Cover")
        tactic.insert(list(tactic).index(normal_cover), rule)
    save(tree, tactics_path)

    visual_path = data / "modded/tech4/brood_crawler.vis"
    visual = ET.parse(visual_path)
    model = find(visual, "model[@name='Default']")
    anim = deepcopy(find(model, "anim[@type='PlasmaPistolAttack']"))
    anim.set("type", ANIMATION)
    model.append(anim)
    save(visual, visual_path)


def stage_start(data, opposed):
    path = data / "db/lists/leaders.xml"
    tree = ET.parse(path)
    decimus = find(tree, "Leader[@Name='Decimus']")
    for starter in decimus.findall("StartingSquad[.='cov_inf_generic_grunt']"):
        decimus.remove(starter)
    if opposed:
        cutter = find(tree, "Leader[@Name='Cutter']")
        for starter in cutter.findall("StartingSquad"):
            cutter.remove(starter)
        # Starting offsets rotate with the base. Place the opposing copies of
        # the stock patrol close to the Walker's original Bedrock position.
        for offset in ("395,0,220", "400,0,230", "407,0,226"):
            ET.SubElement(cutter, "StartingSquad", FlyIn="false", Offset=offset).text = "neutralfor_rm_sentinel_01"
    save(tree, path)


def mute_hull(data):
    path = data / "db/tactics/cov_veh_brood_walker.tactics"
    tree = ET.parse(path)
    tactic = find(tree, "Tactic")
    tactic.remove(find(tactic, "TargetRule[Action='BroodVolleyAttackAction']"))
    save(tree, path)


def stage_crawler_trigger(data, grunt_path):
    """Allow a starter crawler to start a capture and withdraw before boarding."""
    path = data / "db/tactics" / f"{CRAWLER}.tactics"
    tree = ET.parse(path)
    root = tree.getroot()
    tactic = find(root, "Tactic")
    grunt = ET.parse(grunt_path)
    root.insert(list(root).index(tactic), deepcopy(find(grunt, "Action[Name='Capture']")))
    for original in grunt.findall("Tactic/TargetRule[Action='Capture']"):
        rule = deepcopy(original)
        put(rule, "SquadMode", "Normal")
        tactic.insert(0, rule)
    save(tree, path)

    path = data / "modded/tech4/brood_crawler.vis"
    visual = ET.parse(path)
    add_state(visual.getroot(), "Capture", "Idle")
    save(visual, path)


def stage_direct_tracking(data):
    """Aim at the target from launch, then start the existing tracking immediately."""
    path = data / "db/lists/all_objects.xml"
    objects = ET.parse(path)
    assert objects.find(f"Object[@name='{TRACKED_PROJECTILE}']") is None
    missile = ET.SubElement(objects.getroot(), "Object", name=TRACKED_PROJECTILE,
                            parent_element="fx_proj_rocket_01_mp", dbid="10076313276596664193")
    for key, value in {
        "TrackingDelay": "0.02", "TurnRate": "720", "PerturbanceChance": "0",
    }.items():
        put(missile, key, value).set("override_type", "absolute")
    save(objects, path)

    path = data / "db/tactics" / f"{CRAWLER}.tactics"
    tactics = ET.parse(path)
    mounted = find(tactics, f"Weapon[Name='{MOUNT_WEAPON}']")
    mounted.remove(find(mounted, "ProjectileLaunchDirY"))
    put(mounted, "Projectile", TRACKED_PROJECTILE)
    save(tactics, path)


def stage_passenger_gunports(data):
    """Use the same passenger-firing flag as the native Wraith APC."""
    path = data / "db/lists/all_objects.xml"
    objects = ET.parse(path)
    walker = find(objects, f"Object[@name='{WALKER}']")
    flag = "ContainedUnitsUseGunports"
    if walker.find(f"Flag[.='{flag}']") is None:
        ET.SubElement(walker, "Flag").text = flag
    save(objects, path)


def stage_direct_impact(data):
    """Resolve an aimed hit directly at the target, as native shockwaves do."""
    path = data / "db/tactics" / f"{CRAWLER}.tactics"
    tactics = ET.parse(path)
    weapon = find(tactics, f"Weapon[Name='{MOUNT_WEAPON}']")
    for name in ("Projectile", "ProjectileLaunchDirY", "MaxVelocityLead"):
        weapon.remove(find(weapon, name))
    # A 225 DPS weapon at an interval of 0.5 has 112.5 base damage per shot.
    put(weapon, "DamagePerSecond", "112.5")
    put(weapon, "Accuracy", "1")
    put(weapon, "MaxDeviation", "0")
    ET.SubElement(weapon, "UseDPSasDPA")
    hitbox = ET.SubElement(ET.SubElement(weapon, "AOEData"), "Hitbox")
    for tag, value in {
        "Type": "Circle", "Radius": "4", "DamageRatio": "100",
        "Origin": "Target", "FriendlyFire": "false",
    }.items():
        put(hitbox, tag, value)
    save(tactics, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("reaver_tactics", type=Path)
    parser.add_argument("--opposed", action="store_true", help="Place stock Sentinel copies with the AI")
    parser.add_argument("--crawler-trigger", type=Path, metavar="GRUNT_TACTICS",
                        help="Enable a crawler-only way to provoke the actual patrol in this diagnostic")
    delivery = parser.add_mutually_exclusive_group()
    delivery.add_argument("--direct-tracking", action="store_true",
                        help="Launch toward the target and shorten the mounted rocket's tracking delay")
    delivery.add_argument("--direct-impact", action="store_true",
                          help="Test immediate target-centered damage without using projectile collision")
    parser.add_argument("--passenger-gunports", action="store_true",
                        help="Enable native contained-unit firing from the existing cover points")
    args = parser.parse_args()
    shutil.copytree(args.baseline, args.destination)
    data = args.destination / "data"
    stage_mounted_fire(data, args.reaver_tactics)
    stage_start(data, args.opposed)
    mute_hull(data)
    if args.crawler_trigger:
        stage_crawler_trigger(data, args.crawler_trigger)
    if args.direct_tracking:
        stage_direct_tracking(data)
    if args.direct_impact:
        stage_direct_impact(data)
    if args.passenger_gunports:
        stage_passenger_gunports(data)
    print(args.destination.resolve())


if __name__ == "__main__":
    main()
