"""Replace the v0.1.0 Skitterer flag queue with timed Brood Walker spawning."""

import argparse
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import CRAWLER, WALKER, find, put
from stage_brood_guardian_fire import save
from stage_brood_order_controls import REAR_CONTROLS


SPAWN_INTERVAL_SECONDS = 20
SPAWNS_PER_WALKER = 3
SPAWN_ACTION = "SpawnSkitterers"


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
    save(objects, objects_path)

    techs_path = db / "lists/techs.xml"
    techs = ET.parse(techs_path)
    effects = find(techs, "Tech[@name='cov_basic']/Effects")
    effects.remove(find(effects, f"Effect[@subtype='CommandEnable'][@CommandData='{CRAWLER}']"))
    save(techs, techs_path)

    tactics_path = db / "tactics" / find(walker, "Tactics").text
    tactics = ET.parse(tactics_path)
    root = tactics.getroot()
    tactic = find(root, "Tactic")
    spawn = ET.Element("Action")
    put(spawn, "Name", SPAWN_ACTION)
    put(spawn, "ActionType", "SpawnSquad")
    put(spawn, "SquadType", CRAWLER)
    # SpawnSquad uses WorkRate as its interval in seconds.
    put(spawn, "WorkRate", str(SPAWN_INTERVAL_SECONDS))
    put(spawn, "Count", str(SPAWNS_PER_WALKER))
    ET.SubElement(spawn, "DontAutoRestart")
    root.insert(list(root).index(tactic), spawn)
    ET.SubElement(tactic, "PersistentAction").text = SPAWN_ACTION
    save(tactics, tactics_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Expanded v0.1.0 playtest package")
    parser.add_argument("destination", type=Path, help="New staged package directory")
    args = parser.parse_args()
    stage(args.baseline, args.destination)
