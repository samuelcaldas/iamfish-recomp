"""Plan (and optionally apply) the Android texture overrides for the migrated Unity project.

Default --check writes the plan and exits 2 when importer .meta files still need the Android block.
--apply writes only the Android platformSettings entry of each .meta (Linux entry byte for byte kept).
Native .texture2D files (no importer) are inventoried and estimated; they are not converted here.

Args:
  --assets PATH           Unity Assets folder (default generated/unity_project/Assets)
  --report PATH           JSON report (default generated/android-texture-plan.json)
  --refresh-reachability  recompute scene reachability instead of reading the cached copy
  --apply                 write the .meta changes (never run on the shared project by default)
Env: none.
Output: --report JSON with summary, per-class budget, native totals and the change list.
Example: python3 scripts/prepare_android_textures.py --check
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import android_texture_budget as budget_model  # noqa: E402
import android_texture_inventory as inventory  # noqa: E402
import android_texture_policy as policy  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_ASSETS = REPO / 'generated' / 'unity_project' / 'Assets'
DEFAULT_REPORT = REPO / 'generated' / 'android-texture-plan.json'
REACHABILITY_CACHE = REPO / 'generated' / 'android-texture-reachability.json'
EXIT_PENDING = 2
EXIT_BAD_INPUT = 3


def read_exact(path):
    """Meta text with its original line endings, so an untouched file round-trips byte for byte."""
    return path.read_bytes().decode('utf-8')


def plan_meta_changes(assets, items):
    """Return (changes, skipped): the metas whose Android entry differs from the policy."""
    changes, skipped = [], []
    for item in items:
        meta = assets / item['meta']
        try:
            new_text, changed = policy.patch_android(read_exact(meta), *_target(item))
        except ValueError as error:
            skipped.append({'asset': item['asset'], 'reason': str(error)})
            continue
        if changed:
            changes.append({'asset': item['asset'], 'meta': item['meta'], 'role': item['role'], 'new_text': new_text})
    return changes, skipped


def _target(item):
    """(max size, format) for one texture; a role with no decided format gives None and is skipped."""
    return policy.POLICY[item['role']]['max_size'], policy.format_for(item['role'], item['alpha'])


def get_reachability(assets, items, refresh):
    """Scene membership per importer texture, from the cache unless refresh is asked for."""
    if REACHABILITY_CACHE.is_file() and not refresh:
        return json.loads(REACHABILITY_CACHE.read_text(encoding='utf-8'))
    import urp_reachability
    targets = {item['asset'] for item in items}
    result = urp_reachability.serialized_scene_reachability(assets, targets)
    REACHABILITY_CACHE.parent.mkdir(parents=True, exist_ok=True)
    REACHABILITY_CACHE.write_text(json.dumps(result, indent=1, sort_keys=True), encoding='utf-8')
    return result


def build_report(assets, items, natives, changes, skipped, reachability):
    """The JSON report: counts, budget per scene class and native totals (no per-file text)."""
    counts = Counter(item['role'] for item in items)
    result = budget_model.budget(items, reachability)
    return {
        'assets': str(assets),
        'summary': {
            'importer_textures': len(items),
            'by_role': dict(counts),
            'unreferenced_by_materials': sum(1 for item in items if not item['referenced']),
            'metas_needing_change': len(changes),
            'skipped': len(skipped),
            'native_texture2d': len(natives),
            'native_lightmaps': sum(1 for item in natives if item['kind'] != 'other'),
            'native_kinds': dict(Counter(item['kind'] for item in natives)),
            'native_formats': {str(key): value for key, value in sorted(Counter(item['format'] for item in natives).items(), key=str)},
        },
        'budget': result,
        'scene_peaks': budget_model.scene_peaks(result, natives)[:10],
        'native_budget': budget_model.native_budget(natives),
        'skipped': skipped,
        'changes': [{key: value for key, value in change.items() if key != 'new_text'} for change in changes],
    }


def write_report(report, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def apply_changes(assets, changes):
    for change in changes:
        target = assets / change['meta']
        target.write_bytes(change['new_text'].encode('utf-8'))


def parse_args(argv):
    parser = argparse.ArgumentParser(description='Plan or apply Android texture overrides.')
    parser.add_argument('--assets', type=Path, default=DEFAULT_ASSETS)
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    parser.add_argument('--refresh-reachability', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='plan only (default)')
    mode.add_argument('--apply', action='store_true', help='write the .meta changes')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    assets = args.assets.resolve()
    if not assets.is_dir():
        print(f'Assets folder not found: {assets}', file=sys.stderr)
        return EXIT_BAD_INPUT
    roles = inventory.slot_roles(assets)
    items = inventory.importer_textures(assets, roles)
    natives = inventory.native_textures(assets)
    changes, skipped = plan_meta_changes(assets, items)
    reachability = get_reachability(assets, items, args.refresh_reachability)
    report = build_report(assets, items, natives, changes, skipped, reachability)
    write_report(report, args.report)
    print(f'{len(changes)} metas need the Android block; report: {args.report}')
    if args.apply:
        apply_changes(assets, changes)
        print(f'applied {len(changes)} changes')
        return 0
    return EXIT_PENDING if changes else 0


if __name__ == '__main__':
    sys.exit(main())
