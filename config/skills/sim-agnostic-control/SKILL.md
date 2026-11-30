---
name: sim-agnostic-control
description: Structure control code so the same logic runs on mock, sim and real hardware, and test it without a simulator.
metadata:
  opencode/slash: "true"
---
# sim-agnostic-control

Structure control/policy code so the same logic runs on mock, Isaac Lab, Webots, Gazebo and real hardware — and is testable with no simulator installed.

## The contract
- One narrow env interface; every backend implements it; the control core knows nothing else. If the project already has such a layer, use it — never add a second.

```python
class EnvLike(Protocol):
    dt: float                                  # fixed control period [s]
    def reset(self, seed: int | None = None) -> Obs: ...
    def step(self, action: Act) -> tuple[Obs, float, bool, dict]: ...
```

- `Obs`/`Act` are plain arrays (numpy in the core; torch conversion only inside RL adapters). `info` carries timestamps, raw measurements, diagnostics.
- Backends: `MockEnv` (pure Python: integrator/kinematics or recorded data), `SimEnv` (Isaac Lab / Webots / Gazebo adapter), `RealEnv` (hardware I/O). One module each; swap by construction, never via `if sim:` branches in the core.
- Hard rule: modules holding the policy/controller import only numpy/torch + the Protocol. `isaaclab`, `webots`, `rclpy`, `gz.*` appear ONLY in backend adapters. Enforce in CI: a test that imports the core package and fails on any simulator/ROS import.
- RL deployments: do not ship the training-time policy object. Export once to an artifact (Isaac Lab `play.py` writes `exported/policy.pt` + `exported/policy.onnx`) and run that artifact in every backend.

## ROS 2 variant (Humble)
- In ROS 2 the contract is `ros2_control`: one controller_manager, controllers identical everywhere, one `hardware_interface` plugin per backend.
- `mock_components/GenericSystem` is the cheap "sim layer": no simulator process, runs at real loop rates, exercises controllers + transmissions + state interfaces end-to-end. Make it the default CI backend. (Renamed `mock_components/generic_system` in newer distros.)
- Gazebo and Isaac hardware plugins are sibling `hardware_interface`s (plugin names vary with distro/gz version). Swap plugins in the URDF / ros2_control config, never in controller code.

## Time: where ports break
- Two clocks exist: sim time (physics / `/clock`) and wall clock. A loop keyed to the wall clock passes in sim and fails on hardware: jitter -> wrong effective dt -> integration drift -> instability.
- Rules: dt comes from the env (`env.dt`) or header stamps, never `time.time()`/`time.monotonic()` inside the loop; every ROS node consuming sim data gets `use_sim_time:=true`; every sample carries its own `t`.
- When validating timing in sim, pace the sim (Isaac Lab play: `--real-time`).
- Symptom "runs but the ROS side looks frozen/stale": almost always one node on the wrong clock.

## Testing without a simulator
- Golden-file regression: drive `MockEnv` (or replay a recorded backend) with the controller; dump `t, q, qd, u` (+ reward/diagnostics) to `.npz`; compare:

```python
np.testing.assert_allclose(run["u"], golden["u"], rtol=1e-6, atol=1e-9)
```

- Determinism is a build requirement, not luck: one seed for ALL RNG, fixed dt, no wall-clock reads in the loop, no thread scheduling in the control path. If a golden file flakes, fix determinism first, then loosen tolerance — and only as far as the requirement allows.
- Fault injection: a small ROS node (or a MockEnv mode) publishing synthetic `/scan`, `/odom`, joint states. Encode drop, delay, out-of-range and frozen-sensor cases as data/config, not as forks in controller code.

## What to assert
- Tracking metrics, not exact trajectories: rise time, overshoot %, settling time (2% band), steady-state error, tracking RMSE — tolerances from the requirements.
- Exact-trajectory comparison is legitimate ONLY when integrator, dt and step order are identical: MockEnv golden files and same-backend replays. Across backends integrators differ — assert envelopes and metrics there, never decimals.

## Boundary rules (pitfalls that silently kill ports)
- Units: convert once, at the boundary. SI inside the core (m, rad, rad/s, N·m, s); deg/rev/rpm/mm only inside adapters. Write the convention into the Protocol docstring.
- Frames: document the convention once (handedness, up-axis, base/world frames); every adapter normalizes into it on the way in. No ad-hoc sign flips in the core.
- Saturation and limits live ONCE, in the controller output — part of the control law. Backends never re-clip with different bounds; they may only enforce hard safety stops.
- Observation normalization lives in the policy artifact or the adapter, not per-env.

## Do NOT use for
- Tuning gains on real hardware: tune in sim/analysis, validate on hardware.
- ROS 2 graph problems: `ros2-debug`.
- Simulator-specific setup: `isaaclab-headless` / `webots`.
