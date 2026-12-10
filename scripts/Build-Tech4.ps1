[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Isabel,
    [Parameter(Mandatory)][string]$BalancePatch,
    [Parameter(Mandatory)][string]$BuildDirectory,
    [Parameter(Mandatory)][string]$HudDataDirectory,
    [string]$HudArtDirectory,
    [string]$TitlePackage,
    [string]$AttachmentData
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Invoke-Isabel {
    param([string]$Arguments)

    $process = Start-Process -FilePath $script:tool -ArgumentList $Arguments -Wait -PassThru -WindowStyle Hidden
    if ($process.ExitCode -ne 0) {
        throw "Isabel exited with code $($process.ExitCode) while running $Arguments"
    }
}

function Set-PackagePaths {
    param([string]$Path)

    $data = [IO.File]::ReadAllBytes($Path)
    if ($data.Length -lt 22 -or [Text.Encoding]::ASCII.GetString($data, 0, 6) -ne 'capack' -or
        [BitConverter]::ToUInt64($data, 6) -ne 2) {
        throw 'Expected a version 2 Halo Wars 2 package'
    }
    $entryCount = [BitConverter]::ToUInt64($data, 14)
    if ($entryCount -eq 0 -or $entryCount -gt [math]::Floor(($data.Length - 22) / 26)) {
        throw 'Invalid package directory size'
    }
    # The live gameplay database uses the forward-slash paths used by published GTS mods.
    $cursor = 22
    for ($entry = 0; $entry -lt $entryCount; $entry++) {
        if ($cursor + 24 -gt $data.Length) { throw 'Truncated package directory' }
        $pathLength = [BitConverter]::ToUInt64($data, $cursor)
        if ($pathLength -lt 2 -or $pathLength -gt ($data.Length - $cursor - 24)) {
            throw 'Invalid package directory path'
        }
        $pathStart = $cursor + 8
        $pathEnd = $pathStart + [int]$pathLength
        $entryPath = [Text.Encoding]::UTF8.GetString($data, $pathStart, [int]$pathLength)
        # Use the same model and material path layout as the community VIS packages.
        if ($entryPath -notmatch '^[\\/]data[\\/](modded|textures)[\\/]tech4[\\/]') {
            for ($index = $pathStart; $index -lt $pathEnd; $index++) {
                if ($data[$index] -eq 0x5c) { $data[$index] = 0x2f }
            }
        }
        $cursor = $pathEnd + 16
    }
    [IO.File]::WriteAllBytes($Path, $data)
}

function Get-Entry {
    param([xml]$Document, [string]$Tag, [string]$Name)

    $entry = $Document.DocumentElement.SelectSingleNode("$Tag[@name='$Name']")
    if ($null -eq $entry) {
        throw "Missing $Tag '$Name' in the balance patch"
    }
    return $entry
}

function Get-DbId {
    param([string]$Name)

    # The retail object and squad databases use unsigned 64-bit FNV-1a.
    $hash = [bigint]::Parse('14695981039346656037')
    $prime = [bigint]1099511628211
    $mask = [bigint][uint64]::MaxValue
    foreach ($byte in [Text.Encoding]::UTF8.GetBytes($Name.ToLowerInvariant())) {
        $hash = (($hash -bxor [bigint]$byte) * $prime) -band $mask
    }
    return $hash.ToString()
}

function Add-Entry {
    param([xml]$Document, [System.Xml.XmlElement]$Entry, [string]$Name)

    $tag = $Entry.LocalName
    if ($Document.DocumentElement.SelectSingleNode("$tag[@name='$Name']")) {
        throw "The $tag '$Name' already exists"
    }
    $sourceName = $Entry.GetAttribute('name')
    $original = Get-Entry $Document $tag $sourceName
    $Entry.SetAttribute('name', $Name)
    if ($tag -in 'Object', 'Squad') {
        $id = Get-DbId $Name
        if ($Document.DocumentElement.SelectSingleNode("$tag[@dbid='$id']")) {
            throw "The $tag '$Name' has a conflicting database ID"
        }
        $Entry.SetAttribute('dbid', $id)
    }
    [void]$Document.DocumentElement.InsertAfter($Entry, $original)
}

function Set-Field {
    param([System.Xml.XmlElement]$Entry, [string]$Tag, [string]$Value, [hashtable]$Attributes = @{})

    $selector = $Tag
    foreach ($key in $Attributes.Keys) {
        $selector += "[@$key='$($Attributes[$key])']"
    }
    $field = $Entry.SelectSingleNode($selector)
    if ($null -eq $field) {
        $field = $Entry.OwnerDocument.CreateElement($Tag)
        foreach ($key in $Attributes.Keys) {
            $field.SetAttribute($key, $Attributes[$key])
        }
        [void]$Entry.AppendChild($field)
    }
    $field.InnerText = $Value
}

function Add-Command {
    param([System.Xml.XmlElement]$Building, [string]$Type, [int]$Position, [string]$Name,
        [switch]$LeaderAlternatives)

    foreach ($command in $Building.SelectNodes("Command[@Position='$Position']")) {
        if (!$LeaderAlternatives -or $command.GetAttribute('Type') -ne 'TrainSquad' -or
            $command.InnerText -notlike '*_tech4' -or $command.InnerText -eq $Name) {
            throw "Command slot $Position is occupied in $($Building.GetAttribute('name'))"
        }
    }
    $command = $Building.OwnerDocument.CreateElement('Command')
    $command.SetAttribute('Type', $Type)
    $command.SetAttribute('Position', [string]$Position)
    $command.InnerText = $Name
    $firstCommand = $Building.SelectSingleNode('Command')
    [void]$Building.InsertBefore($command, $firstCommand)
}

function Set-TechCommandAccess {
    param([System.Xml.XmlElement]$Tech, [string]$CommandType, [string]$CommandData,
        [string[]]$Buildings, [ValidateSet('0','1')][string]$Amount = '1')

    $document = $Tech.OwnerDocument
    $effect = $document.CreateElement('Effect')
    $effect.SetAttribute('type', 'Data')
    $effect.SetAttribute('amount', $Amount)
    $effect.SetAttribute('subtype', 'CommandEnable')
    $effect.SetAttribute('commandType', $CommandType)
    $effect.SetAttribute('CommandData', $CommandData)
    $effect.SetAttribute('relativity', 'Absolute')
    foreach ($building in $Buildings) {
        $target = $document.CreateElement('Target')
        $target.SetAttribute('type', 'ProtoUnit')
        $target.InnerText = $building
        [void]$effect.AppendChild($target)
    }
    [void]$Tech.SelectSingleNode('Effects').AppendChild($effect)
}

function Set-TechSquadAccess {
    param([System.Xml.XmlElement]$Tech, [string]$Squad, [ValidateSet('0','1')][string]$Amount)

    $document = $Tech.OwnerDocument
    $effect = $document.CreateElement('Effect')
    $effect.SetAttribute('type', 'Data')
    $effect.SetAttribute('amount', $Amount)
    $effect.SetAttribute('subtype', 'Enable')
    $effect.SetAttribute('relativity', 'Absolute')
    $target = $document.CreateElement('Target')
    $target.SetAttribute('type', 'ProtoSquad')
    $target.InnerText = $Squad
    [void]$effect.AppendChild($target)
    [void]$Tech.SelectSingleNode('Effects').AppendChild($effect)
}

function Add-ReinforcedAbilityTargets {
    param([xml]$Techs, [hashtable]$Unit)

    # Stock upgrade techs target individual units by name.
    $stockNames = @($Unit.Icon, $Unit.Parent)
    $effects = $Techs.SelectNodes("/TechTree/Tech/Effects/Effect[@type='Data' and
        (@subtype='AbilityDisabled' or @subtype='ActionEnable' or @subtype='Techlevel')]")
    foreach ($effect in $effects) {
        $techName = $effect.ParentNode.ParentNode.GetAttribute('name')
        if ($techName -notmatch '^(basic$|(?:unsc|cov)_(?:basic$|Leader|tech_)|yapyap_|_POWER_)' -and
            $techName -notin $Unit.AbilityTech) {
            continue
        }
        $target = $effect.SelectNodes("Target[@type='ProtoUnit' or @type='ProtoSquad']") |
            Where-Object { $_.InnerText -in $stockNames } | Select-Object -First 1
        if ($null -ne $target) {
            $reinforcedTarget = $target.CloneNode($true)
            $reinforcedTarget.InnerText = $Unit.Name
            [void]$effect.InsertAfter($reinforcedTarget, $target)
        }
    }
}

function Get-HudEntry {
    param([xml]$Entities, [string]$Key)

    $entry = $Entities.SelectSingleNode("/group/entry[key='$Key']")
    if (-not $entry -or $entry.SelectNodes('value').Count -lt 6) {
        throw "Missing command-wheel entry for $Key"
    }
    return $entry
}

function Set-Tech4Hud {
    param([string]$Source, [string]$Art, [array]$Units)

    $entitiesPath = Join-Path $Source 'data\ui\configuration\hud\entities.xml'
    $stringsPath = Join-Path $Source 'data\db\text\english\uient.xml'
    $entities = [xml]::new()
    $strings = [xml]::new()
    $entities.Load($entitiesPath)
    $strings.Load($stringsPath)
    $artRows = @(
        @{ Upgrade = 'unsc_base_upgrade4'; Texture = 'tech4_planetary_command'; Building = 'unsc_bldg_command'; Label = 'PLANETARY COMMAND' },
        @{ Upgrade = 'cov_base_upgrade4'; Texture = 'tech4_fortress'; Building = 'cov_bldg_builder'; Label = 'FORTRESS' }
    )
    $textures = Join-Path $Source 'data\ui\skins\default\textures\hud\icons\entityicons'
    if ($Art) { New-Item -ItemType Directory -Force -Path $textures | Out-Null }
    foreach ($hq in $artRows) {
        if ($Art) {
            Copy-Item -LiteralPath (Join-Path $Art "$($hq.Texture).ddx") -Destination $textures
            $texturePath = "..\textures\hud\icons\entityIcons\$($hq.Texture)"
            foreach ($key in $hq.Upgrade, "$($hq.Upgrade)_stars") {
                $entry = Get-HudEntry $entities $key
                $values = $entry.SelectNodes('value')
                $values[0].InnerText = $texturePath
                $values[1].InnerText = $texturePath
            }
        }
        if (-not $entities.SelectSingleNode("/group/entry[key='$($hq.Building)_05']")) {
            $existing = Get-HudEntry $entities "$($hq.Building)_04"
            $entry = $existing.CloneNode($true)
            $entry.SelectSingleNode('key').InnerText = "$($hq.Building)_05"
            $values = $entry.SelectNodes('value')
            if ($Art) { $values[0].InnerText = $texturePath }
            $values[3].InnerText = "UIENT.$($hq.Upgrade)_stars.RadialCenter.Name"
            [void]$entities.DocumentElement.InsertAfter($entry, $existing)
        }
        $id = "UIENT.$($hq.Building)_05.RadialCenter.Name"
        $label = $strings.SelectSingleNode("/string_table/str[@id='$id']")
        if ($null -eq $label) {
            $label = $strings.CreateElement('str')
            $label.SetAttribute('id', $id)
            [void]$strings.DocumentElement.AppendChild($label)
        }
        $label.InnerText = $hq.Label
    }

    foreach ($unit in $Units) {
        $template = Get-HudEntry $entities $unit.Icon
        if ($entities.SelectSingleNode("/group/entry[key='$($unit.Name)']")) {
            throw "The HUD key $($unit.Name) already exists"
        }
        $entry = $template.CloneNode($true)
        $entry.SelectSingleNode('key').InnerText = $unit.Name
        $values = $entry.SelectNodes('value')
        $values[3].InnerText = "UIENT.$($unit.Name).RadialEdge.Name"
        $values[4].InnerText = "UIENT.$($unit.Name).RadialEdge.Role"
        [void]$entities.DocumentElement.InsertAfter($entry, $template)

        $oldPrefix = "UIENT.$($unit.Icon)."
        $newPrefix = "UIENT.$($unit.Name)."
        $unitStrings = @($strings.DocumentElement.SelectNodes('str') | Where-Object {
            $_.GetAttribute('id').StartsWith($oldPrefix, [StringComparison]::OrdinalIgnoreCase)
        })
        if ($unitStrings.Count -lt 4) { throw "Missing English tooltip for $($unit.Icon)" }
        foreach ($oldString in $unitStrings) {
            $suffix = $oldString.GetAttribute('id').Substring($oldPrefix.Length)
            switch ($suffix) {
                'RadialCenter.Name' { $suffix = 'RadialCenter.Name' }
                'RadialEdge.Name' { $suffix = 'RadialEdge.Name' }
                'RadialEdge.Role' { $suffix = 'RadialEdge.Role' }
                'RadialEdge.ShortDescr' { $suffix = 'RadialEdge.ShortDescr' }
            }
            $newString = $oldString.CloneNode($true)
            $newString.SetAttribute('id', "$newPrefix$suffix")
            if ($suffix -in 'RadialCenter.Name', 'RadialEdge.Name') {
                $newString.InnerText = $unit.Label
            }
            if ($suffix -eq 'RadialEdge.ShortDescr') {
                $newString.InnerText += "`nTech 4 variant with increased durability"
            }
            [void]$strings.DocumentElement.AppendChild($newString)
        }
    }

    $entities.Save($entitiesPath)
    $strings.Save($stringsPath)
}

$tool = (Resolve-Path -LiteralPath $Isabel).Path
$patch = (Resolve-Path -LiteralPath $BalancePatch).Path
$hudData = (Resolve-Path -LiteralPath $HudDataDirectory).Path
$hudArt = if ($HudArtDirectory) { (Resolve-Path -LiteralPath $HudArtDirectory).Path }
$title = if ($TitlePackage) { (Resolve-Path -LiteralPath $TitlePackage).Path }
$attachments = @{}
if ($AttachmentData) {
    $attachmentRoot = (Resolve-Path -LiteralPath $AttachmentData).Path
    foreach ($mount in @(
        @{ Unit = 'cov_veh_wraith_tech4'; Visual = 'reinforced_wraith'; Part = 'wraith_cheek_armor' },
        @{ Unit = 'cov_veh_locust_tech4'; Visual = 'reinforced_locust'; Part = 'locust_emitter_shroud' },
        @{ Unit = 'unsc_air_vulture_tech4'; Visual = 'reinforced_vulture'; Part = 'vulture_pod_fairings' },
        @{ Unit = 'unsc_veh_grizzly_tech4'; Visual = 'reinforced_grizzly'; Part = 'grizzly_armor_skirts' },
        @{ Unit = 'cov_bldg_builder_05_base'; Visual = 'fortress_command_crown'; Part = 'fortress_command_crown';
           Child = 'cov_prop_tech4_crown'; Offset = '6,0,3' },
        @{ Unit = 'unsc_bldg_command_05_base'; Visual = 'planetary_command_comms'; Part = 'planetary_command_comms';
           Child = 'unsc_prop_tech4_comms'; Offset = '-14,0,-4' }
    )) {
        $visualFile = Join-Path $attachmentRoot "modded\tech4\$($mount.Visual).vis"
        if (Test-Path -LiteralPath $visualFile -PathType Leaf) {
            $attachments[$mount.Unit] = $mount
        }
    }
    if (!$attachments.Count) { throw 'No mounted Tech 4 visuals found in the attachment data directory' }
}
$buildRoot = (New-Item -ItemType Directory -Path $BuildDirectory -Force).FullName
$build = (New-Item -ItemType Directory -Path (Join-Path $buildRoot ([guid]::NewGuid().ToString('N')))).FullName
$source = Join-Path $build 'source'
Invoke-Isabel ('expand "{0}" "{1}"' -f $patch, $source)

$startupConfig = Join-Path $source 'data\startup\game.cfg'
$startup = [IO.File]::ReadAllText($startupConfig)
# Enable the packaged gameplay database, as community balance mods do.
$startup = [regex]::Replace($startup, '(?m)^SkipPatches(?=[ \t]*\r?$)', '-SkipPatches')
[IO.File]::WriteAllText($startupConfig, $startup)

$list = Join-Path $source 'data\db\lists'
$lists = @{}
foreach ($name in 'all_objects','all_squads','techs') {
    $document = [xml]::new()
    $document.Load((Join-Path $list "$name.xml"))
    $lists[$name] = $document
}
$objects = $lists.all_objects
$squads = $lists.all_squads
$techs = $lists.techs

$factions = @(
    @{ Prefix = 'unsc'; Headquarters = 'unsc_bldg_command'; Facility = 'unsc_bldg_fieldArmory_01' },
    @{ Prefix = 'cov'; Headquarters = 'cov_bldg_builder'; Facility = 'cov_bldg_temple_01' }
)

foreach ($faction in $factions) {
    $hq = $faction.Headquarters
    $tech4 = "$($faction.Prefix)_base_upgrade4"
    $faction.Tech = Get-Entry $techs 'Tech' "$($faction.Prefix)_basic"

    $tier3Base = Get-Entry $objects 'Object' "${hq}_04_base"
    $tier3Mp = Get-Entry $objects 'Object' "${hq}_04_mp"
    $tier4Base = $tier3Base.CloneNode($true)
    $tier4Base.SelectSingleNode('SetResource[text()="HQLevel"]').SetAttribute('Amount', '4')
    $tier4BaseName = "${hq}_05_base"
    if ($attachments.ContainsKey($tier4BaseName)) {
        $mount = $attachments[$tier4BaseName]
        $visual = "modded\tech4\$($mount.Visual).vis"
        if ($mount.ContainsKey('Child')) {
            # The stock Flood boss uses untyped child objects for independently rendered parts.
            $prop = $objects.CreateElement('Object')
            $prop.SetAttribute('name', 'unsc_prop_crashedscorpion_01')
            Set-Field $prop 'ObjectClass' 'Building'
            Set-Field $prop 'Visual' $visual
            Set-Field $prop 'Hitpoints' '1'
            foreach ($flag in 'Doppled','Immoveable','NoTieToGround','NonCollideable','NonSolid','NoSoundObject','DontAutoAttackMe','NoCorpse','NotSelectableWhenChildObject') {
                $field = $objects.CreateElement('Flag')
                $field.InnerText = $flag
                [void]$prop.AppendChild($field)
            }
            Add-Entry $objects $prop $mount.Child
            $child = $objects.CreateElement('Object')
            $child.SetAttribute('Offset', $mount.Offset)
            $child.SetAttribute('Rotation', '0')
            $child.InnerText = $mount.Child
            [void]$tier4Base.SelectSingleNode('ChildObjects').AppendChild($child)
        } else {
            Set-Field $tier4Base 'Visual' $visual
        }
    }
    Add-Entry $objects $tier4Base $tier4BaseName

    $tier4Mp = $tier3Mp.CloneNode($true)
    $tier4Mp.SetAttribute('parent_element', "${hq}_05_base")
    Add-Entry $objects $tier4Mp "${hq}_05_mp"

    $tier4Sp = (Get-Entry $objects 'Object' "${hq}_04_sp").CloneNode($true)
    $tier4Sp.SetAttribute('parent_element', "${hq}_05_base")
    Add-Entry $objects $tier4Sp "${hq}_05_sp"

    $tier4 = (Get-Entry $objects 'Object' "${hq}_04").CloneNode($true)
    $tier4.SetAttribute('parent_element', "${hq}_05_sp")
    Add-Entry $objects $tier4 "${hq}_05"

    # Carry the existing HQ's leader restrictions and bonuses forward to its upgraded variants.
    foreach ($suffix in '', '_base', '_mp', '_sp') {
        foreach ($target in $techs.SelectNodes("//Effect[@type='Data']/Target[@type='ProtoUnit' and text()='${hq}_04${suffix}']")) {
            $upgradedTarget = $target.CloneNode($true)
            $upgradedTarget.InnerText = "${hq}_05${suffix}"
            [void]$target.ParentNode.InsertAfter($upgradedTarget, $target)
        }
    }

    Add-Command $tier3Base 'Research' 0 $tech4
    Set-TechCommandAccess $faction.Tech 'Research' $tech4 @("${hq}_04", "${hq}_04_mp")
    $upgrade = (Get-Entry $techs 'Tech' "$($faction.Prefix)_base_upgrade3").CloneNode($true)
    Set-Field $upgrade 'Cost' '800' @{ resourcetype = 'Supplies' }
    Set-Field $upgrade 'Cost' '2000' @{ resourcetype = 'Power' }
    Set-Field $upgrade 'Cost' '3' @{ resourcetype = 'HQLevel' }
    Set-Field $upgrade 'ResearchPoints' '70'
    $upgrade.SelectSingleNode('Effects/Effect[@type="TransformUnit"]').InnerText = "${hq}_05"
    Add-Entry $techs $upgrade $tech4
}

$units = @(
    @{ Faction = 0; Slot = 2; Name = 'unsc_veh_scorpion_tech4'; Parent = 'unsc_veh_scorpion_01_mp'; Icon = 'unsc_veh_scorpion_01'; Label = 'REINFORCED SCORPION'; HP = 30000; Supplies = 1250; Power = 750; AddedPopulation = 13; Time = 75; AbilityTech = 'unsc_scorpion_upgrade2' },
    @{ Faction = 0; Slot = 2; Name = 'unsc_veh_grizzly_tech4'; Parent = 'unsc_veh_grizzly_01'; Icon = 'unsc_veh_grizzly_01'; Label = 'REINFORCED GRIZZLY'; HP = 45000; Supplies = 1450; Power = 900; AddedPopulation = 24; Time = 80; AbilityTech = 'unsc_grizzly_upgrade1' },
    @{ Faction = 0; Slot = 2; Name = 'unsc_veh_johnson_colossus_tech4'; Parent = 'unsc_veh_johnson_colossus_01'; Icon = 'unsc_veh_johnson_colossus_01'; Label = 'REINFORCED COLOSSUS'; HP = 40000; Supplies = 1450; Power = 900; AddedPopulation = 24; Time = 80; AbilityTech = 'unsc_colossus_upgrade1' },
    @{ Faction = 0; Slot = 4; Name = 'unsc_air_vulture_tech4'; Parent = 'unsc_air_vulture_01_mp'; Icon = 'unsc_air_vulture_01'; Label = 'REINFORCED VULTURE'; HP = 16000; Supplies = 1600; Power = 1000; AddedPopulation = 17; Time = 90; AbilityTech = @() },
    @{ Faction = 1; Slot = 2; Name = 'cov_veh_wraith_tech4'; Parent = 'cov_veh_wraith_01_mp'; Icon = 'cov_veh_wraith_01'; Label = 'REINFORCED WRAITH'; HP = 35000; Supplies = 1450; Power = 900; AddedPopulation = 18; Time = 80; AbilityTech = 'cov_wraith_upgrade1' },
    @{ Faction = 1; Slot = 4; Name = 'cov_veh_locust_tech4'; Parent = 'cov_veh_locust_01_mp'; Icon = 'cov_veh_locust_01'; Label = 'REINFORCED LOCUST'; HP = 14500; Supplies = 1600; Power = 1000; AddedPopulation = 22; Time = 90; AbilityTech = @() }
)

foreach ($unit in $units) {
    $name = $unit.Name
    $object = (Get-Entry $objects 'Object' $unit.Parent).CloneNode($true)
    Set-Field $object 'Hitpoints' $unit.HP
    if ($attachments.ContainsKey($name)) {
        Set-Field $object 'Visual' "modded\tech4\$($attachments[$name].Visual).vis"
    }
    if (-not $object.SelectSingleNode('Flag[text()="CannotBeHoloCopied"]')) {
        $flag = $objects.CreateElement('Flag')
        $flag.InnerText = 'CannotBeHoloCopied'
        [void]$object.AppendChild($flag)
    }
    Add-Entry $objects $object $name

    $squad = (Get-Entry $squads 'Squad' $unit.Parent).CloneNode($true)
    Set-Field $squad 'Cost' $unit.Supplies @{ ResourceType = 'Supplies' }
    Set-Field $squad 'Cost' $unit.Power @{ ResourceType = 'Power' }
    Set-Field $squad 'Cost' '4' @{ ResourceType = 'HQLevel' }
    # Squad population is additive with the inherited retail base.
    Set-Field $squad 'Pop' $unit.AddedPopulation @{ Type = 'Unit' }
    Set-Field $squad 'BuildPoints' $unit.Time

    $members = $squad.SelectSingleNode('Units')
    if ($null -eq $members) {
        $members = $squads.CreateElement('Units')
        $members.SetAttribute('override_type', 'absolute')
        [void]$squad.AppendChild($members)
    }
    $member = $members.SelectSingleNode('Unit')
    if ($null -eq $member) {
        $member = $squads.CreateElement('Unit')
        $member.SetAttribute('role', 'normal')
        [void]$members.AppendChild($member)
    }
    $member.SetAttribute('count', '1')
    $member.InnerText = $name

    # The reinforced unit gets its own label and uses the icon for the full vehicle.
    foreach ($flag in $squad.SelectNodes('Flag[starts-with(text(), "UseNameFor")]')) {
        [void]$squad.RemoveChild($flag)
    }
    Set-Field $squad 'MenuIconName' $name
    Add-Entry $squads $squad $name

    $facility = $factions[$unit.Faction].Facility
    $base = Get-Entry $objects 'Object' "${facility}_base"
    $hasLeaderAlternatives = $unit.Faction -eq 0 -and $unit.Slot -eq 2
    Add-Command $base 'TrainSquad' $unit.Slot $name -LeaderAlternatives:$hasLeaderAlternatives
    $factionTech = $factions[$unit.Faction].Tech
    $accessTechs = @($factionTech)
    if ($hasLeaderAlternatives) {
        $accessTechs += Get-Entry $techs 'Tech' 'unsc_LeaderAIForge'
        $accessTechs += Get-Entry $techs 'Tech' 'unsc_LeaderJohnson'
    }
    foreach ($tech in $accessTechs) {
        $stockEffect = $tech.SelectNodes("Effects/Effect[@type='Data' and @subtype='Enable'][Target[@type='ProtoSquad']]") |
            Where-Object { ($_.SelectNodes("Target[@type='ProtoSquad']") | ForEach-Object InnerText) -contains $unit.Icon } |
            Select-Object -First 1
        if ($null -eq $stockEffect) {
            if ($tech -eq $factionTech) { throw "Missing $($unit.Icon) access rule in $($tech.GetAttribute('name'))" }
            continue
        }
        $amount = $stockEffect.GetAttribute('amount')
        Set-TechSquadAccess $tech $name $amount
        Set-TechCommandAccess $tech 'TrainSquad' $name @($facility, "${facility}_mp") $amount
    }
    Add-ReinforcedAbilityTargets $techs $unit
}

foreach ($name in $lists.Keys) {
    $lists[$name].Save((Join-Path $list "$name.xml"))
}

# The published Maethrillian HUD already registers both base-upgrade names and their English labels.
# Use the compatible UI files as provided. Gameplay tables still come from the retail patch.
foreach ($hudFile in 'ui\configuration\hud\entities.xml', 'db\text\english\uient.xml') {
    $hudDestination = Join-Path $source "data\$hudFile"
    New-Item -ItemType Directory -Path (Split-Path -Parent $hudDestination) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $hudData $hudFile) -Destination $hudDestination
}
Set-Tech4Hud $source $hudArt $units

foreach ($mount in $attachments.Values) {
    foreach ($path in "modded\tech4\$($mount.Visual).vis", "modded\tech4\$($mount.Part).ugx",
        "textures\tech4\$($mount.Part)") {
        $destination = Join-Path $source "data\$path"
        New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $attachmentRoot $path) -Destination $destination -Recurse
    }
}

if ($title) {
    $expandedTitle = Join-Path $build 'title'
    Invoke-Isabel ('expand "{0}" "{1}"' -f $title, $expandedTitle)
    $logo = 'data\ui\skins\default\textures\frontend\splashlogo.ddx'
    $logoDestination = Join-Path $source $logo
    New-Item -ItemType Directory -Path (Split-Path -Parent $logoDestination) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $expandedTitle $logo) -Destination $logoDestination
}

$runtime = (New-Item -ItemType Directory -Path (Join-Path $build 'runtime')).FullName
$package = Join-Path $runtime 'tech-4-skirmish.pkg'
Invoke-Isabel ('pack "{0}" "{1}"' -f $source, $package)
Set-PackagePaths $package
$manifestPath = Join-Path $runtime '1_11_2931_2_file_manifest.xml'
$published = [DateTimeOffset]::UtcNow
$epoch = $published.ToUnixTimeSeconds()
$timestamp = $published.ToString('yyyy-MM-ddTHH:mm:ssZ', [cultureinfo]::InvariantCulture)
Set-Content -LiteralPath $manifestPath -Encoding UTF8 -Value "<manifest published_utc=`"$epoch`" published_utc_str=`"$timestamp`" />"
Invoke-Isabel ('manifest "{0}"' -f $manifestPath)

[xml]$manifest = Get-Content -LiteralPath $manifestPath -Raw
$entries = @($manifest.SelectNodes('/manifest/file'))
if ($entries.Count -ne 1 -or $entries[0].GetAttribute('new') -ne 'tech-4-skirmish.pkg' -or
    $entries[0].GetAttribute('crc32') -notmatch '^[1-9][0-9]*$') {
    throw 'The update manifest must register the single Tech 4 package'
}
Get-ChildItem -LiteralPath $runtime -File
