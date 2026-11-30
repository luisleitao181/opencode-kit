---
name: kinematics-math
description: Compute and verify FK, IK, Jacobians and dynamics from a URDF with yourdfpy and Pinocchio, including the checks that catch silently wrong numbers.
metadata:
  opencode/slash: "true"
---
# kinematics-math — FK/IK/Jacobians/dynamics from a URDF (yourdfpy + Pinocchio; headless)

Pipeline: validate the URDF (yourdfpy) -> compute (Pinocchio) -> verify against the URDF before trusting any number. Never call viewers — agents cannot see GUIs.

## Parse & validate: yourdfpy (`pip install yourdfpy`)

Why it and not urdfpy/urdf_parser_py — from the author's robustness test on 12 real-world URDFs: urdfpy 4/12, urdf_parser_py 6/12, yourdfpy 12/12; urdfpy is unmaintained. yourdfpy decouples parsing from validation and mesh loading, and falls back to lenient XML recovery.

```python
import yourdfpy
robot = yourdfpy.URDF.load("robot.urdf", load_meshes=False)  # build_scene_graph=True (default) enables FK
ok = robot.validate()                    # False -> read robot.errors
robot.update_cfg({"shoulder_pan": 0.1, "elbow": -0.5})   # dict by joint name; runs FK
T = robot.get_transform("tool_link")     # 4x4 pose of tool_link in the base frame
robot.num_actuated_joints; robot.actuated_joint_names; robot.cfg; robot.center_cfg
lim = robot.joint_map["shoulder_pan"].limit   # .lower/.upper/.effort/.velocity — may be None
```
- `load_meshes=False` = fast, headless, no mesh files needed; `validate_filenames()` checks mesh paths exist.
- yourdfpy is parse/validate/FK only. Jacobians, IK, dynamics -> Pinocchio.

## Compute: Pinocchio (`pip install pin` / conda-forge `pinocchio`)

```python
import numpy as np, pinocchio as pin
model = pin.buildModelFromUrdf("robot.urdf", pin.JointModelFreeFlyer())  # drop the joint arg = fixed base
data = model.createData()
fid = model.getFrameId("tool_link")

# FK — the ordering is NOT optional:
pin.forwardKinematics(model, data, q)    # joint placements data.oMi
pin.updateFramePlacements(model, data)   # frame placements data.oMf — valid ONLY after the line above
# one-shot: pin.framesForwardKinematics(model, data, q)

J = pin.computeFrameJacobian(model, data, q, fid, pin.LOCAL)  # (6, model.nv); LOCAL | LOCAL_WORLD_ALIGNED | WORLD
```
- Reading `data.oMf` without a fresh `forwardKinematics` at the same `q` returns stale values — no exception, silently wrong. Prefer the one-shot calls.
- `pin.LOCAL` = axes move with the frame; `LOCAL_WORLD_ALIGNED` = world axes at the frame origin (what controls usually mean); `WORLD` = at the world origin, rarely wanted.

## Dynamics (same model/data)

```python
tau = pin.rnea(model, data, q, v, a)                # inverse dynamics, (nv); v=a=0 -> gravity only
h   = pin.nonLinearEffects(model, data, q, v)       # C(q,v)v + g(q)
pin.crba(model, data, q); M = np.triu(data.M) + np.triu(data.M, 1).T   # data.M is UPPER TRIANGLE ONLY — symmetrize
pin.computeRNEADerivatives(model, data, q, v, a)    # -> data.dtau_dq, data.dtau_dv, data.M
```
- Pick by question: FK -> `framesForwardKinematics`; IK -> Jacobian + `integrate`; torques -> `rnea`; equation of motion -> `crba` + `nonLinearEffects`; gradients -> `computeRNEADerivatives`.
- Invariant when both are right: `rnea(q, 0, a) - computeGeneralizedGravity(model, data, q) == M @ a`.

## IK — pick the smallest tool

- Damped least squares (one target, no constraints; singularity-safe; enforce joint limits yourself):
```python
q, damp, DT = pin.neutral(model), 1e-6, 1e-1
for _ in range(1000):
    pin.framesForwardKinematics(model, data, q)
    iMd = data.oMf[fid].actInv(oMdes)
    err = pin.log(iMd).vector
    if np.linalg.norm(err) < 1e-4: break
    J = pin.computeFrameJacobian(model, data, q, fid, pin.LOCAL)
    J = -np.dot(pin.Jlog6(iMd.inverse()), J)
    v = -J.T @ np.linalg.solve(J @ J.T + damp * np.eye(6), err)
    q = pin.integrate(model, q, v * DT)          # NEVER q += v * DT
```
- pink (`pip install pin-pink`; API below is v4.x) — several weighted tasks + limits from the model:
```python
from pink import Configuration, solve_ik
from pink.tasks import FrameTask, PostureTask
conf = Configuration(model, data, pin.neutral(model))
task = FrameTask("tool_link", position_cost=1.0, orientation_cost=0.1); task.set_target(oMdes)
posture = PostureTask(cost=1e-3); posture.set_target(pin.neutral(model))
for _ in range(500):
    v = solve_ik(conf, [task, posture], dt=6e-3, solver="quadprog")
    conf.integrate_inplace(v, dt)
```
  Differential method: converges to the NEAREST optimum; add a PostureTask to regularize redundancy.
- `pinocchio.casadi` (`from pinocchio import casadi as cpin`) needs a CasADi-enabled build: symbolic FK/Jacobians for NLP/MPC. Overkill for a one-off solve.

## Verify before trusting (catches ~90% of errors)

1. `robot.validate()` is True and `robot.errors` is empty.
2. FK at the zero configuration matches the URDF: yourdfpy `get_transform("tool_link")` after `update_cfg(robot.zero_cfg)` vs Pinocchio `data.oMf[fid]` at `pin.neutral(model)` — `np.allclose(atol=1e-9)`.
3. Limits: `model.lowerPositionLimit`/`upperPositionLimit` finite where the URDF has `<limit>`. Continuous joints having ±inf is CORRECT; inf on a prismatic/revolute joint = missing `<limit>`.
4. Frame names are exact strings (`base_link` vs `base` vs `tool0`): diff `[f.name for f in model.frames]` against `robot.link_map` keys. Pinocchio adds `universe` and joint frames; yourdfpy's root is `robot.base_link`.
5. Jacobian shape: assert `J.shape == (6, model.nv)`.
6. SI throughout: rad, m, s; `<limit effort>` is N·m (revolute/continuous) or N (prismatic); `<limit velocity>` rad/s or m/s.

## Pitfalls that bite silently

- `nq != nv` — free-flyer (nq += 7, nv += 6) and spherical joints (4/3). Continuous joints are 1/1 and do NOT cause it (a common wrong claim). Consequence: `data.M` is (nv, nv), `J` is (6, nv), `q` has nq entries — code indexing q, v and M by one "joint index" mixes spaces. Symptom: works on a test robot (nq == nv), ships wrong.
- Quaternions in `q` are [x, y, z, w] — w LAST (free-flyer: [px,py,pz,qx,qy,qz,qw]). ROS 2 `geometry_msgs/Quaternion` puts w first. A swap mirrors rotations with NO error. scipy `Rotation.as_quat()` is [x,y,z,w] — matches Pinocchio.
- Mimic joints: yourdfpy folds them (not in `actuated_joints`); Pinocchio's mimic support is version-dependent — verify DOF counts from both sides agree before solving anything.

## Do NOT use for

- Control-law design or tuning (PID/MPC/LQR gains) — different task.
- ROS graph problems -> `ros2-debug`; node/package conventions -> `ros2-python`; simulator setup -> their skills.
- Trivial arms: a planar 2-link arm is two trig lines and a 2x2 Jacobian on paper — use this pipeline to VERIFY such math, not to avoid doing it.
