# Walker playtest v0.1.0

## Install on Windows

1. Install Halo Wars 2 locally and launch it once. Close the game before changing mod builds.
2. Extract the playtest ZIP. In Haruspis, place the extracted folder in the configured **Halo Wars 2 local mods** location. The folder contains `tech-4-skirmish.pkg` and `1_11_2931_2_file_manifest.xml` together.
3. In Haruspis, choose **Library → Local Mods** and launch the playtest. Everyone joining a private match should use the same ZIP and the same active mod set.
4. In-game, open **Skirmish → Custom Match**. Select **Bedrock** and play as **Decimus** for the starter Walker and three crawlers. To train extra Walkers early, raise **Starting Supply** and **Starting Power** in the lobby’s **Game Settings**.

[Haruspis and Halo Wars 2 local mod guide](https://docs.new-arcadia.net/getting-started-hw2)

## Controls

- Select a crawler and right-click the Walker to occupy an available roof mount. The Walker can carry three. Extra crawlers stay separate.
- Select the Walker and right-click an enemy to attack. The roof crawlers do most of the damage against air.
- Click the base of a small red rally flag near the Walker’s starting position to train a **Skitterer** for 100 supplies and 10 power. This build uses a stationary production flag.
- Train more **Brood Walkers** from the **War Council** at Tech 4. Each costs 1,600 supplies, 1,000 power, and 25 population.

## What to test

Use the same build on two PCs, then watch the same fight from both clients. Check the roof mounts, Sentinel damage, extra crawler arrival, and new Walker production at the War Council. Local Bedrock Skirmish and the no-capture guardian clear have been verified. Two-PC synchronization and onboard crawler production are open.

Report results in [GitHub Issues](https://github.com/johworks/halo-wars-3-playtest/issues/new/choose) with the release version.

## Timed Skitterer trial

In the issue #2 test build, each Brood Walker attempts to spawn one free Skitterer every 20 game seconds, starting 20 seconds after the Walker enters play. The Skitterer spawns beside the Walker's position at that moment. The stationary flag is removed and no production input is required.

The trial cap is six living Brood Walker Skitterers per player, shared across all of that player's Walkers. The three starting Skitterers count whether they are mounted or on the ground. A Walker skips a cycle at the cap and checks again 20 seconds later, so a loss opens a slot for a future cycle.

On Bedrock as Decimus, move the starter Walker away from the starting area and deselect it. Check that new Skitterers appear beside it up to six total. Wait through at least two more cycles, then lose a Skitterer and verify that a later cycle fills the vacancy. Check the old flag position and the Walker's controls for removal of manual production.
