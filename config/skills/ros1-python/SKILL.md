---
name: ros1-python
description: Conventions and checklist for writing ROS 1 (Noetic) nodes and packages in Python with rospy and catkin, including the Python 3 and time pitfalls.
metadata:
  opencode/slash: "true"
---
# ros1-python — rospy node and package conventions for Noetic (Python 3.8, catkin, Ubuntu 20.04)

ROS 1 (rospy) only — rclpy/ament/colcon belong to `ros2-python`. Diagnosing a running graph -> `ros1-debug`.

## Skeleton

```python
#!/usr/bin/env python3                                  # 'env python' is WRONG on 20.04: no `python` binary
import rospy
from geometry_msgs.msg import Twist

def main():
    rospy.init_node("driver", anonymous=True)          # random suffix: instances replace nobody
    pub = rospy.Publisher("cmd_vel", Twist, queue_size=10)
    rate = rospy.Rate(50)                              # 50 Hz, sim-time aware, shutdown aware
    try:
        while not rospy.is_shutdown():
            pub.publish(Twist())
            rate.sleep()                               # NOT time.sleep()
    finally:
        pass                                           # close serial/GPIO handles here

if __name__ == "__main__":
    main()
```

- `anonymous=True`: multiple instances get unique names instead of killing each other's registrations.
- `queue_size`: messages buffered per subscriber connection; oldest dropped when full. `None` = unbounded = memory blowup. Omitting it warns and defaults to infinite — always set it.
- `rospy.spin()` only for pure-callback nodes; the `while not rospy.is_shutdown()` loop for anything on a schedule.
- `rate.sleep()`/`rospy.sleep()` honour `/use_sim_time` and shutdown; `time.sleep()` does neither.
- `try/finally`: rospy unregisters pubs/subs on shutdown; hardware handles are yours to close.

## Params

- `rospy.get_param("~max_speed", 0.5)` — `~` is the private namespace, resolved as `/driver/max_speed`.
- Private = `<param>` inside the `<node>` tag; global = top-level `<param>`; bulk = `rosparam load file.yaml [namespace]`.
- Every tunable is a param with a default; nothing hardcoded.

## Time

- `rospy.Time.now()`, `rospy.Duration(...)`, `rospy.Rate(hz)`.
- Bag replay: `/use_sim_time` must be `true` on the param server BEFORE the nodes start (`rosbag play --clock`). Not set: `now()` runs on wall clock, tf lookups and `message_filters` drop everything. Set but no `/clock` arriving: `now() == 0` and every `Rate`/`sleep` blocks forever — a hung node, not a crashed one.

## TF

- `tf2_ros.Buffer()` + `tf2_ros.TransformListener(buf)`; `buf.lookup_transform(target, source, rospy.Time(0))` — `Time(0)` = latest available. `can_transform()` first, or catch `tf2.LookupException`/`ExtrapolationException`.
- The `tf` package is deprecated — new code uses tf2_ros only.

## Messages and Python 3

- Custom types: `msg/` and `srv/` files, generated at build (`message_generation` -> `message_runtime`); `from my_pkg.msg import Foo`; installed to `devel/lib/python3/dist-packages`.
- Noetic is Python 3 ONLY; real failure modes: `print x` (SyntaxError — the node dies at import, see the log), `#!/usr/bin/env python` (no such interpreter on 20.04), script not `chmod +x` (`rosrun` cannot find it).
- Editing a `.msg` without rebuilding -> md5 mismatch -> nobody connects to the topic.

## catkin package layout

- `package.xml` format 2: one `<depend>` per package; split only when semantics differ (`<build_depend>message_generation</build_depend>` + `<exec_depend>message_runtime</exec_depend>`).
- `CMakeLists.txt`: `catkin_python_setup()` when shipping a python package via `setup.py`, otherwise `scripts/` + `catkin_install_python(PROGRAMS scripts/driver.py DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})` — and `chmod +x` the script.
- `setup.py`:

```python
from setuptools import setup
from catkin_pkg.python_setup import generate_distutils_setup

d = generate_distutils_setup(packages=["my_pkg"], package_dir={"": "src"})
setup(**d)
```

## Threading

- Every subscriber connection and every `rospy.Timer` callback runs in its own thread — lock shared state.
- No blocking service calls inside subscriber callbacks: they stall that connection and deadlock when the handler needs a lock the callback holds. Do RPC from a `rospy.Timer` or a worker thread.
- `rospy.Timer(rospy.Duration(0.1), cb)` for periodic work.
- QoS does not exist in ROS 1 — only `queue_size`.

## Tests

- `<test_depend>rostest</test_depend>` + `<test_depend>rosunit</test_depend>`; `test/*.test` launch files with `<test pkg="my_pkg" type="test_foo.py" test-name="test_foo"/>`.
- `catkin_make run_tests` (or `catkin build --make-args run_tests`), then `catkin_test_results build`.

## Check before calling it done

1. `catkin_make` (or `catkin build` — pick one, never mix) completes clean.
2. `source devel/setup.bash` in the shell you test from, not the one that built.
3. `rosrun my_pkg driver.py` starts with no traceback; once through `roslaunch --screen`.
4. `timeout 5 rostopic hz /cmd_vel` shows the expected rate; `rostopic echo -n1` sane values.
5. `rosparam get /driver/max_speed` returns the documented default.

## Do NOT use for

- ROS 2 nodes (rclpy, ament, colcon) -> `ros2-python`.
- Diagnosing a live graph -> `ros1-debug`.
- C++ node code.
