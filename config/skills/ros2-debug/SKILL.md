---
name: ros2-debug
description: Deterministic headless CLI diagnosis of a ROS 2 graph (topics, QoS, DDS discovery, launch logs). Load when something "doesn't work" in ROS 2 and evidence is needed.
metadata:
  opencode/slash: "true"
---
# ros2-debug — deterministic headless CLI diagnosis of ROS 2 (Humble; Jazzy differences marked)

Evidence over guesses. Run the steps in order; each either rules out a class of causes or narrows to one. Read-only by default; WRITE actions need user approval. Wrap blocking tools in `timeout N` — `echo`, `hz`, `bw`, `tf2_echo` spin forever.

## Order of operations (bisect)

1. Reproduce & capture (skip if a launch is already running — never start a duplicate): `ros2 launch <pkg> <file>.launch.py > /tmp/launch.out 2>&1`; `grep "All log files" /tmp/launch.out` → that run's log dir.
2. Environment — rules out wrong domain/RMW/distro: `ros2 doctor --report` and read the `RMW MIDDLEWARE`, `NETWORK CONFIGURATION` and `PACKAGE VERSIONS` sections.
   - `ROS_DOMAIN_ID` / `RMW_IMPLEMENTATION` must be identical on every shell and machine involved (Fast DDS and Cyclone DDS never interoperate).
   - `AMENT_PREFIX_PATH`/`PYTHONPATH` must not mix two distros (`/opt/ros/humble` + `/opt/ros/jazzy`) → broken imports and types.
   - `ROS_LOCALHOST_ONLY=1` silently blocks remote discovery (Humble). Iron+ replaces it with `ROS_AUTOMATIC_DISCOVERY_RANGE`.
   - This kit's `policies` deny `env`/`printenv` (they expose provider keys), so read individual values from `ros2 doctor --report` or ask the user; never try to dump the environment.
3. Dead/alive fork: `ps -ef | grep -E '<exe>|component_container|ros2 launch' | grep -v grep` — dead → step 9; alive → continue.
4. Graph: `ros2 node list`; `ros2 topic list -t`. Missing name → namespace/remap/wrong launch. Extra name → ghost row. Contradicts `ps` → `ros2 daemon stop`, re-run (CLI restarts it lazily; the daemon caches the graph from its startup env).
5. Wiring: `ros2 topic info /t -v` — per endpoint: node name, namespace, topic type, GID, QoS profile. Forks:
   - `Publisher count: 0` → publisher never started or died → steps 3/9.
   - `Type: [a, b]` (a list, not one type) → two different types on one topic; no data can ever flow.
   - `Unknown topic '/t'` while `ros2 topic list` shows it → stale daemon → `ros2 daemon stop`.
   - pubs and subs present, still no data → QoS block / large-message block.
6. Rates before samples: `timeout 5 ros2 topic hz /t`; `timeout 5 ros2 topic bw /t`.
7. One bounded sample: `timeout 10 ros2 topic echo /t --once`.
8. Node internals: `ros2 node info /n` (real names after remaps); `ros2 param get /n use_sim_time` (true + paused sim = "no data"); `timeout 5 ros2 run tf2_ros tf2_echo <parent> <child>`.
9. Logs: `LATEST=$(ls -td ~/.ros/log/*/ | head -1)`; `tail -n 50 $LATEST/launch.log`; `grep -rnE 'ERROR|FATAL|Traceback|died|signal' $LATEST | tail -20`.
   - Humble: node stdout is NOT on the console — nodes default `output='log'` → stdout in `launch.log`, stderr on console + `launch.log`; per-process `<proc>-stdout.log`/`-stderr.log` only with `output='own_log'|'full'`.
10. Cross-machine only: host A `ros2 multicast receive`, host B `ros2 multicast send`, then reverse. Probes pass but nodes missing → redo step 2 on both hosts and diff; also `getent hosts $(hostname)` — must resolve to the LAN IP, not 127.x (127.x = discovered, unreachable locators).

## Symptom -> likely cause -> evidence

| Symptom | Likely cause | Run |
|---|---|---|
| Topic listed, `echo --once` times out | QoS/type mismatch, or dead publisher | `ros2 topic info /t -v` (count, Type list, Reliability/Durability) |
| Same node name twice | two processes create the same node: second launch, `respawn=True` crash-loop, container loaded twice | `ps -ef | grep <exe>`; owner `ps -o ppid=,cmd= -p <pid>`; `grep -c 'has died' $LATEST/launch.log` |
| Warning `Publisher already registered for provided node name` | duplicate name inside ONE process | inspect that process's nodes/threads; step 9 |
| Works with `ros2 run`, not from launch | launch shell env / remaps / params / `use_sim_time` differ; stdout hidden in launch.log | diff step-2 env; `ros2 node info /n`; `ros2 param get /n use_sim_time` |
| Nodes visible across machines, no data | hosts file maps hostname to 127.x; locators unreachable | `getent hosts $(hostname)` on each machine |
| One machine sees nothing | `ROS_DOMAIN_ID` / `RMW_IMPLEMENTATION` / `ROS_LOCALHOST_ONLY` mismatch, multicast blocked | step 2 on both; `ros2 multicast` both directions |
| Only large topics (images/clouds) drop | UDP fragmentation + BEST_EFFORT depth-5 sensor QoS | `ros2 topic bw /t`, `hz`, `info -v` |
| Python edit changes nothing | stale `install/` (built without `--symlink-install`) | `ls -l install/<pkg>/lib/python3*/site-packages/` — symlinks or copies? |
| Impossible graph | stale `ros2 daemon` | `ros2 daemon stop`, re-run |

## QoS incompatibility

- Pairs that NEVER match (no data, no error anywhere): pub `BEST_EFFORT` + sub `RELIABLE`; pub `VOLATILE` + sub `TRANSIENT_LOCAL` (late joiner of a latched topic).
- `ros2 topic echo` adapts its own QoS and says so: "Some, but not all, publishers are offering … Falling back to …". That line proves the publisher's QoS; if echo works and your node does not, your subscription is stricter.
- Prove it on the wire: `timeout 10 ros2 topic echo /t --once --qos-reliability reliable` (no data → publisher is best-effort); `timeout 10 ros2 topic echo /map --once --qos-durability transient_local` (gets the latched map without waiting for a republish).

## Large messages (Image, PointCloud2)

- Signatures: `echo --once` flaky; `hz` far below expected; `bw` ≪ hz × payload; `A message was lost!!!`.
- Causes: `sensor_data` preset is BEST_EFFORT depth 5 (bursts overflow it); messages >64 KB fragment over UDP and one lost fragment drops the sample; publisher outpacing the transport.
- Fix directions (needs a code change + approval): RELIABLE with a deeper queue; compressed formats; Fast DDS profile via `FASTRTPS_DEFAULT_PROFILES_FILE` (Cyclone: `CYCLONEDDS_URI`).

## Context discipline

- Never stream: `--once` or `timeout N` (`echo` has no `-n` count flag).
- Prefer `hz`, `bw`, `info`, `node info` over `echo`; sample data last, once.
- Big messages: `--no-arr`, `--field pose.pose.position`, `--truncate-length 16`; never `-f/--full-length`.
- Params: `ros2 param list /n | head`, `ros2 param get /n <name>`, not a wholesale `param dump`.
- Logs: `tail`/`grep`, never `cat` a whole `launch.log`.

## Safety: read-only defaults

- READ-ONLY: everything above plus `ros2 param get|list`, `ros2 service type`, `ros2 interface show`; `ros2 multicast send` only emits UDP probes.
- WRITE — never without explicit user confirmation: `ros2 topic pub` (on real hardware `/cmd_vel` and actuator topics CAN DRIVE THE ROBOT — never a "test publish"), `ros2 param set`, `ros2 service call`, `ros2 action send_goal`, `ros2 lifecycle set`, `kill`/`pkill`/relaunch of the user's stack, long `ros2 bag record`.
- On a real robot: state the exact command and its physical effect, then wait.

## Humble vs Jazzy

- `~/.ros/log/latest` symlink: Iron+. Humble: `ls -td ~/.ros/log/*/ | head -1`.
- `ros2 topic echo --timeout N`: Jazzy+. Humble: wrap in `timeout`.
- `ROS_LOCALHOST_ONLY` (Humble) vs `ROS_AUTOMATIC_DISCOVERY_RANGE` (Iron+).
- Multi-bag `ros2 bag play <b1> <b2>`: Iron+. Humble: one bag per command.
- Default middleware differs per install — always read `RMW_IMPLEMENTATION` from `ros2 doctor`, never assume.

## Do NOT use for

- rclpy conventions, node/package structure, writing nodes or launch files -> `ros2-python`.
- rosbag record/play/inspect workflows -> rosbag skill.
- Simulator internals (Isaac Sim/Webots/Unity) -> their skills.
- GUI tools (rqt/RViz/Foxglove/PlotJuggler) — headless here.
