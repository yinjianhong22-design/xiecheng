"""将携程候选按景点ID分片、合并五字段评论；只处理本地数据。"""
import argparse
import csv
import json
from pathlib import Path

from dedup import DedupSet
from filter import filter_aged
from main import load_targets
from models import read_csv, write_csv


def partition_targets(inputs, directory, shards=2):
    if shards < 1:
        raise ValueError('分片数必须大于0')
    directory = Path(directory)
    if directory.exists():
        raise FileExistsError(f'请指定新目录，不覆盖现有分片: {directory}')
    targets = {}
    for source in inputs:
        for target in load_targets(Path(source)):
            if target['platform'] != 'ctrip':
                raise ValueError('仅支持携程候选')
            key = target['spot_id']
            if key in targets and targets[key]['city'] != target['city']:
                raise ValueError(f'同一景点ID被标注不同城市，先核实: {key}')
            targets.setdefault(key, target)
    if not targets:
        raise ValueError('没有候选目标')
    directory.mkdir(parents=True)
    fields = ['city', 'url', 'scope', 'verification_status']
    groups = [[] for _ in range(shards)]
    for index, target in enumerate(targets.values()):
        groups[index % shards].append(target)
    paths = []
    for index, group in enumerate(groups, 1):
        path = directory / f'shard_{index:02d}.targets.csv'
        with path.open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for target in group:
                writer.writerow({'city': target['city'], 'url': target['url'],
                                 'scope': 'garden_candidate', 'verification_status': 'candidate_unverified'})
        paths.append(path)
    manifest = {'unique_spots': len(targets), 'groups': [
        {'targets': str(path), 'spot_ids': [t['spot_id'] for t in group]}
        for path, group in zip(paths, groups)],
        'note': '分片按景点ID无交集；执行器仍须遵守网站限制，评论需最终去重。'}
    (directory / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return paths


def merge_comments(inputs, output):
    paths = [Path(path) for path in inputs]
    output = Path(output)
    derived = [output, output.with_name(output.stem + '.aged.csv')]
    if any(p.resolve() in {v.resolve() for v in paths} for p in derived):
        raise ValueError('合并输出不能覆盖输入')
    if any(path.exists() for path in derived):
        raise FileExistsError('请使用新的合并输出文件')
    comments = []
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
        comments.extend(read_csv(path))
    unique = DedupSet().filter_new(comments)
    write_csv(unique, output)
    write_csv(filter_aged(unique), derived[1])
    return {'input_rows': len(comments), 'unique_rows': len(unique),
            'matched_rows': len(filter_aged(unique)), 'output': str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    split = commands.add_parser('split')
    split.add_argument('--inputs', nargs='+', required=True, type=Path)
    split.add_argument('--directory', required=True, type=Path)
    split.add_argument('--shards', type=int, default=2)
    merge = commands.add_parser('merge')
    merge.add_argument('--inputs', nargs='+', required=True, type=Path)
    merge.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.command == 'split':
        print('\n'.join(map(str, partition_targets(args.inputs, args.directory, args.shards))))
    else:
        print(json.dumps(merge_comments(args.inputs, args.output), ensure_ascii=False))


if __name__ == '__main__':
    main()
