---
name: ros1-debug
description: Deterministic headless CLI diagnosis of a ROS 1 (Noetic) system - roscore, registration, rostopic/rosnode wiring, launch logs. Load when something "doesn't work" in ROS 1 and evidence is needed.
metadata:
  opencode/slash: "true"
---
# ros1-debug — deterministic headless CLI diagnosis of ROS 1 Noetic (rospy, catkin, Ubuntu 20.04)

ROS 1 only: one roscore, XML-RPC registration, catkin workspaces. ROS 2 (rclpy, DDS, colcon) is a different system -> `ros2-debug`. Evidence over guesses: run the stages in order, stop at the first failure. Everything is read-only except the Safety block.

## Order of operations (bisect)

1. Master up?
   - `rosnode list` — an answer (even an empty list) means the master is reachable.
   - "Cannot communicate with master" = master down or wrong URI -> stage 2.
   - `ps aux | grep -E "roscore|rosmaster"` — a second roscore anywhere on the network = split-brain graph.
2. Right master for THIS shell?
   - `echo $ROS_MASTER_URI` — must be `http://<host>:11311` of the one real master.
     (Read vars one at a time with `echo`; kit policies deny `env`/`printenv`.)
   - Stale URI at a dead roscore: this shell sees nothing while the system runs fine elsewhere.
   - `echo $ROS_IP $ROS_HOSTNAME`; if both are set, `ROS_IP` wins — unset one.
   - `ROS_HOSTNAME=localhost` on a machine others must reach: they dial their OWN localhost and connections silently never form. Advertise a routable `ROS_IP`.
   - Two roscorers: `rosnode list` differs per machine; keep exactly one master, identical `ROS_MASTER_URI` everywhere.
   - Multi-machine: TCP 11311 to the master plus the ephemeral TCPROS ports must pass every firewall.
3. Process alive?
   - `ps aux | grep -E "<executable>|roslaunch"` — dead -> stage 9 (logs); alive -> continue.
4. Node registered?
   - `rosnode info /my_node` — pubs, subs, services, params, and the URI it advertises.
   - `rosnode ping /my_node`.
   - `rostopic list` works but `rosnode ping` fails: the master is fine (list only reads it); the node's advertised URI is unreachable — `ROS_HOSTNAME`/`ROS_IP`/firewall on that node's machine, or a stale registration from a dead node.
5. Pub/sub actually paired?
   - `rostopic list -v` — the full wiring map: every topic, type, and node name on each side.
   - `rostopic info /topic` — `Publishers:` AND `Subscribers:` must both be non-empty.
   - `rostopic type /topic` — same type string on both ends?
   - `Subscribers: None` = wrong topic name/namespace, not "no data" — cross-check `rosnode info`.
   - "md5sum mismatch" in node logs = same message name, different definition in overlay vs underlay -> rebuild in ONE workspace (see table).
6. Rate/bandwidth (before any echo):
   - `timeout 5 rostopic hz /topic` — expected rate? "no new messages received" = silent publisher or dead connection -> stage 5.
   - `timeout 5 rostopic bw /topic`.
7. One bounded sample:
   - `rostopic echo -n1 --noarr /topic` — single message, arrays elided.
   - `rostopic echo -p -n1 /topic` — CSV.
   - Never an open-ended `echo` on a high-rate or big-message topic.
8. Node internals:
   - `rosparam get /my_node/<exact_key>` — exact key, never `rosparam get /` wholesale.
   - `rosservice list | grep <pattern>`; `rosservice type /srv`; `rosservice info /srv`.
9. Logs and offline checks:
   - `ls -l ~/.ros/log/latest/` — symlink to the newest run dir (`ROS_LOG_DIR` moves it).
   - `tail -n 100 ~/.ros/log/latest/my_node-*.log`; `grep -nE "ERROR|FATAL|Traceback" ~/.ros/log/latest/`.
   - `grep -n "has died" ~/.ros/log/latest/launch.log` — roslaunch's own record of dead nodes.
   - roslaunch pipes node stdout/stderr to log files unless `output="screen"`: a Python traceback lands in `~/.ros/log/latest/<node>-*.log`, not the terminal. `roslaunch --screen` forces it to the terminal. From `rosrun`, the traceback is on the terminal.
   - `roslaunch --nodes my.launch` — nodes it WOULD run, no execution.
   - `roslaunch --dump-params my.launch` — every param it WOULD set.
   - `roswtf` — against the live system; catches URI/env/launch mistakes.
   - `catkin_topological_order .` — if installed; overlay/build-order suspicions.

## Symptom -> likely cause -> evidence

| Symptom | Likely cause | Evidence |
|---|---|---|
| Node missing from the graph | died at startup (import/syntax) or never launched | `roslaunch --nodes`; `tail -n 100 ~/.ros/log/latest/<node>-*.log`; set `required="true"` so a death kills the launch visibly |
| Topic exists, no data | pub/sub not paired, or publisher silent | `rostopic info /t` — one side `None`; `timeout 5 rostopic hz /t` -> "no new messages received" |
| Works locally, not across machines | localhost-advertised `ROS_HOSTNAME`/`ROS_IP`, firewall | `rostopic list` OK + `rosnode ping` fails from the remote machine |
| Params silently overridden | param set twice (launch, `rosparam load`, node code) | `roslaunch --dump-params`; `rosparam get /exact/key`; `rosparam list | grep <name>` |
| Launch arg not propagated | no `default` and not passed; typo in `$(arg x)` | launch aborts on a required arg; warns on unused args; `roslaunch --nodes` / `--dump-params` |
| Python node dies, no visible traceback | output not on screen | `roslaunch --screen`; `tail -n 100 ~/.ros/log/latest/*.log` |
| Stale build | `catkin_make` vs `catkin build` mixed; `devel/` vs `install/`; wrong shell sourced | `rospack find <pkg>` (which overlay wins); `echo $CMAKE_PREFIX_PATH` (priority order); `rosmsg md5 pkg/Msg` per sourced shell |
| Message type mismatch between workspaces | same message name, different definition, different md5 | md5sum-mismatch lines in `~/.ros/log/latest/*.log`; compare `rosmsg md5 pkg/Msg` in each sourced env |
| `use_sim_time` / bag replay | `--clock` without `/use_sim_time`, or `/use_sim_time` without `/clock` | `rosparam get /use_sim_time`; `timeout 5 rostopic hz /clock`; `now()==0` + sleeps hung forever = set but no `/clock` |

## Context discipline

- `-n1`, `--noarr`, `-p`; prefer `hz`/`bw`/`info` over `echo`; sample data last, once.
- `timeout N` around every watch command (`hz`/`bw` spin forever; `-n1` exits by itself).
- `rosparam get` on exact keys; `tail -n 100` or `grep`, never `cat` a whole log file.

## Safety: read-only defaults

- READ-ONLY: everything above (list/info/ping, hz/bw, `echo -n1`, `rosparam get|list`, `rosservice list|type|info`, `roswtf`, log reads).
- WRITE — state the exact command and its physical effect, then wait: `rostopic pub` on `/cmd_vel` or any actuator topic CAN DRIVE a real robot; `rosparam set`; `rosservice call` (may actuate/reset hardware); `rosnode kill` / `rosnode cleanup`; starting a second roscore.

## Do NOT use for

- ROS 2 (rclpy, `ros2` CLI, DDS, colcon) -> `ros2-debug`.
- Writing nodes or packages (rospy skeleton, catkin layout, tests) -> `ros1-python`.
- Bag record/play/filter/convert -> `rosbag-inspect`.
- GUI tools (rqt/rviz) — headless here.
