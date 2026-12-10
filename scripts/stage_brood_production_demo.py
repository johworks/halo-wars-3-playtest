"""Stage a Bedrock demonstration of Brood Walker production during combat."""

import argparse
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from stage_brood_garage_trial import find
from stage_brood_guardian_fire import save


def stage_match(source, destination):
    shutil.copytree(source, destination)
    leaders_path = destination / "data/db/lists/leaders.xml"
    tree = ET.parse(leaders_path)

    decimus = find(tree, "Leader[@Name='Decimus']")
    headquarters = find(decimus, "StartingUnit[@BuildOther='cov_bldg_builder_02']")
    headquarters.set("BuildOther", "cov_bldg_builder_05")
    find(decimus, "Resource[@Type='Supplies']").text = "5000"
    find(decimus, "Resource[@Type='Power']").text = "3200"
    council = ET.Element("StartingUnit", Offset="137,0,36")
    council.text = "cov_bldg_temple_01"
    decimus.insert(list(decimus).index(headquarters) + 1, council)

    cutter = find(tree, "Leader[@Name='Cutter']")
    for starter in cutter.findall("StartingSquad"):
        cutter.remove(starter)
    # Offsets are relative to the opposing Bedrock headquarters. The front
    # aircraft let the mounted crawlers use their working anti-air weapons.
    opponents = (
        ("unsc_air_hornet_01", "395,0,220"),
        ("unsc_air_hornet_01", "400,0,230"),
        ("unsc_air_hornet_01", "407,0,226"),
        ("unsc_air_hornet_01", "384,0,220"),
        ("unsc_veh_scorpion_01", "365,0,215"),
        ("unsc_veh_scorpion_01", "356,0,235"),
    )
    for squad, offset in opponents:
        ET.SubElement(cutter, "StartingSquad", FlyIn="false", Offset=offset).text = squad
    save(tree, leaders_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    stage_match(args.source, args.destination)
