---
name: rosbag-inspect
description: Inspect, slice and convert rosbag2/MCAP and ROS 1 .bag recordings offline with the mcap CLI and the rosbags library. Load when analysing recorded data without a live ROS graph.
metadata:
  opencode/slash: "true"
---
# rosbag-inspect — offline rosbag2/MCAP inspection, slicing and conversion (Humble, headless)

Files only: no live ROS graph, no GUI, no `bag play`. Order is always: inventory (sizes, counts, rates) -> slice (topic + time) -> a handful of decoded samples. Read-only by default; recording/playing/converting are writes (Safety).

## First: inventory, never a dump

1. `du -sh <bag>`; `head -n 80 <bag>/metadata.yaml` — storage id, file list (`relative_file_paths`), `compression_format`, per-topic type + message count.
2. Rates/sizes: `mcap info bag_0.mcap` (message count, duration, per-channel Hz, compression) or `ros2 bag info <bag_dir>` (needs ROS + the bag's storage plugin, but NOT the message packages — it reads metadata only).
3. Only then slice (below) and sample `| head -n 5` at most. Never `cat` a whole topic; never dump PointCloud2/images — extract fields programmatically (rosbags) or one topic to CSV.

## mcap CLI (standalone binary; no ROS, no Python deps)

Current CLI is the Rust rewrite (v0.4.x); older Go builds differ — trust `mcap <cmd> --help`.
- `mcap info F` — counts, duration, Hz per channel, chunk compression.
- `mcap list channels F` / `mcap list schemas F` — topic -> type / encodings + whether definitions are embedded.
- `mcap cat F --topics /tf --format=ndjson | head -n 5` — decoded samples; `--format=csv --topics X` flattens ONE topic to columns. Global `--time-format nanoseconds|seconds|rfc3339`.
- `mcap doctor F` — structural check (indexes, summary, record order); `--strict-message-order`.
- `mcap filter F -o /tmp/opencode/slice.mcap -y '/tf|/odom' -S <ns-or-RFC3339> -E <ns>` — slice by topic regex (`-y` include, `-n` exclude) and time; `--output-compression zstd|lz4|none`.
- `mcap merge -o merged.mcap a.mcap b.mcap`; `mcap recover damaged.mcap -o recovered.mcap` (exit 3 = lossy, 1 = nothing recovered); `mcap convert in.db3 out.mcap` (also `in.bag`).
- Remote: `mcap info s3://bucket/f.mcap`; rewrite commands need `--allow-remote-scan`.

## rosbags (pure-Python, no ROS install)

`pip install rosbags` (Ternaris; distinct from ROS's rosbag2). Runs on CI/laptops with no `/opt/ros`; ships standard message definitions per distro.

```python
from pathlib import Path
from rosbags.highlevel import AnyReader
from rosbags.typesys import Stores, get_typestore

with AnyReader([Path("/data/bag_2024_01_26")]) as reader:  # rosbag2: ONE dir; rosbag1: several .bag files
    conns = [c for c in reader.connections if c.topic == "/imu_raw/Imu"]
    for conn, ts, raw in reader.messages(connections=conns):
        msg = reader.deserialize(raw, conn.msgtype)
        print(ts, msg.header.frame_id)
```
- Pre-Iron .db3 (no embedded definitions): `AnyReader([Path(bag)], default_typestore=get_typestore(Stores.ROS2_HUMBLE))`.
- Custom messages on a ROS-less machine: `add = get_types_from_msg(Path("pkg/msg/Foo.msg").read_text(), "pkg/msg/Foo")` then `typestore.register(add)` and pass it as `default_typestore`.
- Rewriting/converting without ROS: `rosbags.rosbag2.Writer` / `rosbags.rosbag1.Writer`.

## Embedded message definitions (the Iron boundary)

- rosbag2 >= Iron embeds message definitions (self-contained; MCAP is the default storage). Humble-era .db3 does NOT: `ros2 bag play/convert` needs the message packages' workspace sourced, and `mcap convert` refuses the file.
- `.mcap` always embeds schemas; ROS 1 `.bag` always did. Converting a Humble .db3 to .mcap once makes it portable.
- Humble default storage is sqlite3; a `.mcap` bag on Humble needs `ros-humble-rosbag2-storage-mcap` for ros2 tools — or just use the mcap CLI.

## Choosing the path

| Situation | Use |
|---|---|
| ROS sourced + plugin available | `ros2 bag info <dir>`; `ros2 bag convert` |
| No ROS (CI, laptop) | mcap CLI (.mcap/.bag) + rosbags (.db3 too) |
| .db3 (Humble default) | rosbag2 tools / rosbags; `mcap convert` only for Iron+ bags |
| .mcap (Iron+ default) | mcap CLI; ros2 tools need the storage plugin |
| .bag (ROS 1) | `mcap convert`, AnyReader, or rosbags |
| Split bag | ros2 tools take the directory (metadata.yaml glues files); mcap CLI takes each file |

Humble `out.yaml` for `ros2 bag convert` (newer rosbag2 renames `all:` to `all_topics:`):
```yaml
output_bags:
- uri: /tmp/opencode/conv    # required
  storage_id: mcap           # or sqlite3; required
  all: true                  # or topics: [/tf, /odom] — empty selection = empty bag
```

## Pitfalls

- `No storage could be initialized` = missing storage plugin, NOT corruption.
- RMW is irrelevant offline: rosbag2 never records or needs it for info/convert. QoS/RMW only matter when `bag play` publishes onto a live graph.
- Compressed .db3 (`--compression-mode message|file`): only rosbag2 with the compression plugin can read it; `sqlite3` and mcap tools cannot. Decompress via `ros2 bag convert` first.
- Split bags: `relative_file_paths` lists several files — a missing one breaks ros2 tools.
- sqlite corruption: `sqlite3 bag.db3 "PRAGMA integrity_check;"`. Record with `--storage-preset-profile resilient` for bags you cannot lose.
- Truncated .mcap: `mcap doctor`, then `mcap recover`.
- Timestamps: `log_time` (record clock) vs `publish_time` (header stamp); `filter -S/-E` slices on log time.

## Safety

- READ-ONLY: everything above plus `sqlite3` SELECTs / `integrity_check`.
- NEEDS APPROVAL: `ros2 bag record` (fills disk — bound with `--max-bag-size`/`--max-bag-duration`, watch `df -h`); `ros2 bag play` (publishes onto the live graph — on real hardware it CAN DRIVE THE ROBOT); `mcap filter/merge/convert/recover` and any Writer code (default to /tmp/opencode).

## ROS 1 (.bag)

ROS 1 rosbag: one self-describing binary file, no `metadata.yaml` (that is rosbag2). `rosbag info` is the metadata. Nothing below needs a live master.

- `rosbag info in.bag` — sizes, duration, per-topic counts and types.
- Replay: `rosparam set /use_sim_time true` FIRST, start consumers, then `rosbag play in.bag --clock -r 2 -s 5.0 -u 10.0` (2x speed, start 5 s in, 10 s window). Subset: `--topics /tf /odom`.
- `rosbag play` publishes onto the live graph — on real hardware it CAN DRIVE THE ROBOT (confirm first).
- Slice: `rosbag filter in.bag out.bag "topic == '/tf'"` — Python expression over `topic`, `m` (message), `t` (time); writes a new bag.
- Interrupted recording (unplayable bag): `rosbag reindex broken.bag` — rebuilds the index, keeps the original as `broken.bag.orig`.
- Compression: `rosbag compress --bz2 in.bag` (smaller) or `--lz4` (faster); `rosbag decompress` reverses; play reads both transparently.
- No ROS install needed: the `rosbags` library (`rosbags.rosbag1`, also `AnyReader`) reads/writes `.bag`; `rosbags-convert` does rosbag1 <-> rosbag2; `mcap convert in.bag out.mcap` produces `.mcap` for the mcap CLI (flag names vary by version — `mcap convert --help` first).

## Do NOT use for

- Live graph problems (topics silent, nodes missing, QoS) -> `ros2-debug`.
- Writing recording/playback nodes, rclpy conventions -> `ros2-python`.
- GUI bag tools (Foxglove/RViz/PlotJuggler) — headless here.
