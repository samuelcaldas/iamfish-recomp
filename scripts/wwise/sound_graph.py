"""The sound description for the game's player, from parsed banks. Imported by scripts/wwise/convert_banks.py.

Every value the player needs is flat and typed, because Unity's JsonUtility reads neither dictionaries nor mixed lists.
Volumes are in dB, pitch in cents, times in milliseconds, filters in the 0 to 100 scale of Wwise.
"""
from __future__ import annotations

import struct
import xml.etree.ElementTree as ElementTree

import bank_xml as xml

Node = ElementTree.Element

KINDS = {
    "CAkSound": "sound", "CAkActorMixer": "mixer", "CAkRanSeqCntr": "random", "CAkSwitchCntr": "switch",
    "CAkLayerCntr": "layer", "CAkMusicRanSeqCntr": "playlist", "CAkMusicSegment": "segment", "CAkMusicTrack": "track",
    "CAkMusicSwitchCntr": "switch", "CAkBus": "bus", "CAkAuxBus": "bus",
}
# Action number without its scope byte: name in the description.
ACTIONS = {0x01: "stop", 0x02: "pause", 0x03: "resume", 0x04: "play", 0x0A: "volume", 0x0B: "resetVolume",
           0x0C: "volume", 0x0E: "lowpass", 0x12: "state", 0x13: "parameter", 0x21: "event"}
SCOPE_OBJECT, SCOPE_ALL = {3, 5}, {4, 5}
# Parameter numbers of RTPC curves: name of the property they drive.
CURVE_PROPERTIES = {0: "volume", 2: "pitch", 3: "lowpass", 4: "highpass", 5: "volume", 7: "volume", 13: "speed"}
STATE_PROPERTIES = {0: "volume", 2: "pitch", 3: "lowpass", 4: "highpass", 5: "volume", 6: "volume", 7: "volume"}
PROPERTY_LOOP, PROPERTY_ATTENUATION, PROPERTY_OUTPUT_BUS = 58, 70, 24
ACTION_DELAY, ACTION_FADE, ACTION_PROBABILITY = 15, 16, 17
SCALE_DECIBEL, ACCUMULATE_MULTIPLY, GAME_PARAMETER = 2, 3, 0
SPATIAL_MODE_BITS, ATTENUATION_BIT = 3, 8
KEEP_OLD_BIT, WHOLE_GAME_BIT = 1, 4
BUILT_IN_DISTANCE = 1


def curve(node: Node) -> dict:
    points = [item for item in node.iter("object") if item.get("name") == "AkRTPCGraphPoint"]
    return {"decibel": xml.integer(node, "eScaling") == SCALE_DECIBEL,
            "x": [xml.number(point, "From") for point in points], "y": [xml.number(point, "To") for point in points],
            "shape": [xml.integer(point, "Interp") for point in points]}


def curves(node: Node, skipped: set[str]) -> list[dict]:
    """Parameter curves that the player can follow; the names of the others go to skipped."""
    found = []
    for item in (part for part in node.iter("object") if part.get("name") == "RTPC"):
        parameter = next(part for part in item.iter("field") if part.get("name") == "ParamID")
        name = CURVE_PROPERTIES.get(int(parameter.get("value")))
        if name is None or xml.integer(item, "rtpcType") != GAME_PARAMETER:
            skipped.add(f"curve {parameter.get('valuefmt')} type {xml.integer(item, 'rtpcType')}")
            continue
        found.append({"parameter": xml.integer(item, "RTPCID"), "property": name,
                      "multiply": xml.integer(item, "rtpcAccum") == ACCUMULATE_MULTIPLY, **curve(item)})
    return found


def add_properties(target: dict, values: dict[int, float]) -> dict:
    for number, value in values.items():
        name = STATE_PROPERTIES.get(number)
        if name:
            target[name] = target.get(name, 0.0) + value
    return target


def states(node: Node, state_values: dict[int, dict]) -> list[dict]:
    found = []
    for group in (part for part in node.iter("object") if part.get("name") == "AkStateGroupChunk"):
        for state in (part for part in group.iter("object") if part.get("name") == "AkState"):
            found.append({"group": xml.integer(group, "ulStateGroupID"), "state": xml.integer(state, "ulStateID"),
                          **state_values.get(xml.integer(state, "ulStateInstanceID"), {})})
    return found


def positioning(node: Node) -> dict:
    """Wwise separates distance loss from panning, and so does the player."""
    bits = xml.integer(node, "uBits3d")
    return {"ownPosition": bool(xml.integer(node, "bPositioningInfoOverrideParent")),
            "panned": bool(bits & SPATIAL_MODE_BITS), "attenuated": bool(bits & ATTENUATION_BIT)}


def limit_fields(node: Node) -> dict:
    """How many copies may sound at once, for each object or in the whole game."""
    settings_node = xml.child(node, "AdvSettingsParams")
    if settings_node is None:
        return {}
    bits = xml.integer(settings_node, "byBitVector")
    return {"limit": xml.integer(settings_node, "u16MaxNumInstance"), "keepOld": bool(bits & KEEP_OLD_BIT),
            "wholeGame": bool(bits & WHOLE_GAME_BIT)}


def ducks(node: Node) -> list[dict]:
    """Buses that become quieter while this bus sounds."""
    return [{"bus": xml.integer(item, "BusID"), "volume": xml.number(item, "DuckVolume"),
             "fadeOut": xml.number(item, "FadeOutTime"), "fadeIn": xml.number(item, "FadeInTime")}
            for item in node.iter("object") if item.get("name") == "AkDuckInfo"]


def random_fields(node: Node) -> dict:
    items = [part for part in node.iter("object") if part.get("name") == "AkPlaylistItem"]
    return {"children": [xml.integer(item, "ulPlayID") for item in items],
            "weights": [xml.integer(item, "weight") for item in items],
            "sequence": bool(xml.integer(node, "eMode")), "continuous": bool(xml.integer(node, "bIsContinuous")),
            "avoidRepeat": xml.integer(node, "wAvoidRepeatCount"), "loop": xml.integer(node, "sLoopCount"),
            "transition": xml.integer(node, "eTransitionMode"), "transitionTime": xml.number(node, "fTransitionTime")}


def switch_fields(node: Node) -> dict:
    packages = [part for part in node.iter("object") if part.get("name") == "CAkSwitchPackage"]
    cases = [(xml.integer(item, "ulSwitchID"), child) for item in packages for child in xml.values(item, "NodeID")]
    return {"group": xml.integer(node, "ulGroupID"), "defaultCase": xml.integer(node, "ulDefaultSwitch"),
            "cases": [case for case, _ in cases], "children": [child for _, child in cases],
            "follows": bool(xml.integer(node, "bIsContinuousValidation")), "usesState": xml.integer(node, "eGroupType") == 1}


def music_switch_fields(node: Node) -> dict:
    groups = xml.values(node, "ulGroup")
    if len(groups) != 1:
        raise ValueError(f"music switch with {len(groups)} groups")
    pairs = list(zip(xml.values(node, "key")[1:], xml.values(node, "audioNodeId")))
    pairs = [(key, child) for key, child in pairs if child]
    return {"group": groups[0], "cases": [key for key, _ in pairs], "children": [child for _, child in pairs],
            "defaultCase": 0, "follows": True, "usesState": True}


def layer_fields(node: Node) -> dict:
    """Crossfade curves: gain of each child against a parameter."""
    blends = []
    for layer in (part for part in node.iter("object") if part.get("name") == "CAkLayer"):
        parameter = xml.values(layer, "rtpcID")[-1]
        for item in (part for part in layer.iter("object") if part.get("name") == "CAssociatedChildData"):
            blends.append({"child": xml.integer(item, "ulAssociatedChildID"), "parameter": parameter, **curve(item)})
    return {"children": xml.values(node, "ulChildID"), "blends": blends}


def playlist_fields(node: Node) -> dict:
    items = [part for part in node.iter("object") if part.get("name") == "AkMusicRanSeqPlaylistItem"]
    root, songs = items[0], [item for item in items if xml.integer(item, "NumChildren") == 0]
    return {"children": [xml.integer(item, "SegmentID") for item in songs],
            "loops": [xml.integer(item, "Loop") for item in songs], "loop": xml.integer(root, "Loop"),
            "sequence": True}


def segment_fields(node: Node) -> dict:
    marks = sorted(float(item.get("value")) for item in node.iter("field") if item.get("name") == "fPosition")
    return {"children": xml.values(node, "ulChildID"), "entry": marks[0], "duration": marks[-1] - marks[0]}


def track_fields(node: Node) -> dict:
    return {"media": xml.integer(node, "sourceID"), "playAt": xml.number(node, "fPlayAt"),
            "trimBegin": xml.number(node, "fBeginTrimOffset"), "trimEnd": xml.number(node, "fEndTrimOffset")}


FIELDS = {
    "CAkSound": lambda node: {"media": xml.integer(node, "sourceID")}, "CAkRanSeqCntr": random_fields,
    "CAkSwitchCntr": switch_fields, "CAkMusicSwitchCntr": music_switch_fields, "CAkLayerCntr": layer_fields,
    "CAkMusicRanSeqCntr": playlist_fields, "CAkMusicSegment": segment_fields, "CAkMusicTrack": track_fields,
}


def common_fields(node: Node, state_values: dict[int, dict], skipped: set[str]) -> dict:
    values = xml.properties(node)
    offsets = {number: pair for number, pair in xml.ranges(node).items() if number in (xml.VOLUME, xml.PITCH)}
    fields = {"id": xml.integer(node, "ulID"), "kind": KINDS[node.get("name")],
              "parent": xml.integer(node, "DirectParentID"), "bus": xml.integer(node, "OverrideBusId"),
              "loop": int(values.get(PROPERTY_LOOP, 1)), "attenuation": int(values.get(PROPERTY_ATTENUATION, 0)),
              "volumeRange": list(offsets.get(xml.VOLUME, ())), "pitchRange": list(offsets.get(xml.PITCH, ())),
              "curves": curves(node, skipped), "states": states(node, state_values), "ducks": ducks(node),
              **limit_fields(node), **positioning(node)}
    add_properties(fields, values)
    fields["volume"] = fields.get("volume", 0.0) + values.get(PROPERTY_OUTPUT_BUS, 0.0)
    return fields


def sound_node(node: Node, state_values: dict[int, dict], skipped: set[str]) -> dict:
    return {**common_fields(node, state_values, skipped), **FIELDS.get(node.get("name"), lambda _: {})(node)}


def action(node: Node) -> dict:
    number = xml.integer(node, "ulActionType")
    scope, values = number & 0xFF, xml.properties(node)
    kind = ACTIONS.get(number >> 8, f"unknown {number:#06x}")
    fields = {"kind": kind, "target": xml.integer(node, "idExt"), "onObject": scope in SCOPE_OBJECT,
              "everything": scope in SCOPE_ALL and kind in ("stop", "pause", "resume"),
              "delay": values.get(ACTION_DELAY, 0.0), "fade": values.get(ACTION_FADE, 0.0),
              "probability": values.get(ACTION_PROBABILITY, 100.0)}
    listed = xml.child(node, "listElementException")
    fields["except"] = xml.values(listed, "ulID") if listed is not None else []
    if kind == "state":
        fields.update(group=xml.integer(node, "ulStateGroupID"), target=xml.integer(node, "ulTargetStateID"))
    if xml.field(node, "base") is not None:
        fields.update(value=xml.number(node, "base"), offset=xml.integer(node, "eValueMeaning") == 2)
    return fields


def attenuation(node: Node) -> dict:
    """Curves by use: 0 is the volume of the dry sound, 3 the low-pass filter, 4 the high-pass filter."""
    tables = [part for part in node.iter("object") if part.get("name") == "CAkConversionTable"]
    fields = {"id": xml.integer(node, "ulID")}
    for name, use in (("volume", 0), ("lowpass", 3), ("highpass", 4)):
        index = xml.integer(node, f"curveToUse[{use}]", -1)
        if 0 <= index < len(tables):
            fields[name] = curve(tables[index])
    return fields


def switch_ids(item: Node, bank: bytes) -> list[int]:
    """In a switch driven by a parameter, the curve holds switch ids where wwiser reads floats, so take the bytes."""
    offsets = [int(part.get("offset")) for part in item.iter("field") if part.get("name") == "To"]
    return [struct.unpack_from("<I", bank, offset)[0] for offset in offsets]


def settings(root: Node, bank: bytes) -> dict:
    """Start values of parameters and the switches that follow one."""
    chunk = xml.child(root, "GlobalSettingsChunk")
    parameters = [{"id": xml.integer(item, "RTPC_ID"), "value": xml.number(item, "fValue"),
                   "ramp": xml.integer(item, "rampType"), "up": xml.number(item, "fRampUp"),
                   "down": xml.number(item, "fRampDown"),
                   "distance": xml.integer(item, "eBindToBuiltInParam") == BUILT_IN_DISTANCE} for item in xml.child(chunk, "pRTPCMgr")
                  if xml.field(item, "RTPC_ID")]
    switches = []
    for item in xml.child(chunk, "pItems"):
        points = curve(item)
        switches.append({"group": xml.integer(item, "SwitchGroupID"), "parameter": xml.integer(item, "rtpcID"),
                         "x": points["x"], "cases": switch_ids(item, bank)})
    return {"parameters": parameters, "drivenSwitches": switches}


def build(root: Node, init_bank: bytes) -> tuple[dict, set[str]]:
    """The whole description and the features left out. init_bank holds the bytes of Init.bnk."""
    every: dict[tuple[str, int], Node] = {}
    for _, item in xml.objects(root):
        identifier = xml.integer(item, "ulStateID" if item.get("name") == "CAkState" else "ulID")
        every.setdefault((item.get("name"), identifier), item)
    names, skipped = xml.names(root), set()
    state_values = {key[1]: add_properties({}, xml.properties(item)) for key, item in every.items() if key[0] == "CAkState"}
    actions = {key[1]: action(item) for key, item in every.items() if key[0].startswith("CAkAction")}
    events = [{"id": key[1], "name": names.get(key[1], ""), "actions": [actions[number] for number in xml.values(item, "ulActionID")]}
              for key, item in every.items() if key[0] == "CAkEvent"]
    nodes = [sound_node(item, state_values, skipped) for key, item in every.items() if key[0] in KINDS]
    losses = [attenuation(item) for key, item in every.items() if key[0] == "CAkAttenuation"]
    skipped.update(f"object {key[0]}" for key in every if key[0] not in KINDS and
                   key[0] not in ("CAkState", "CAkEvent", "CAkAttenuation") and not key[0].startswith("CAkAction"))
    return {**settings(root, init_bank), "events": events, "nodes": nodes, "attenuations": losses}, skipped
