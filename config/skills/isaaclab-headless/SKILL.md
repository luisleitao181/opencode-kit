---
name: isaaclab-headless
description: Run Isaac Lab training and evaluation headless on Linux/NVIDIA: flags, log layout, resume/eval, and the failure signatures worth knowing.
metadata:
  opencode/slash: "true"
---
# isaaclab-headless

Run Isaac Lab training/eval on Linux + NVIDIA GPU with no window, and get file evidence out. You cannot see a GUI: every command runs `--headless` and must end with files on disk, never "look at the screen".

## 0. Confirm versions before anything else
- `isaaclab.sh` has no `--version` flag (unknown args print help and exit 1). Check instead: `cat _isaac_sim/VERSION` (binary install) or `./isaaclab.sh -p -m pip list | grep -i isaac` / `pip show isaacsim isaaclab` (pip install).
- Hard pairing, ABI-locked, no workaround: Isaac Sim 4.x <-> Python 3.10; 5.x <-> 3.11 (6.0 announced -> 3.12). `./isaaclab.sh -c` / `-u` builds it.
- First suspect on ANY `ImportError`, wheel-not-found or `.so` load failure: python mismatch.
- Version-dependent: Isaac Lab main dropped Isaac Sim <= 4.2; current line is Isaac Sim 5.1 + torch 2.7.0+cu128; ROS 2 Humble's python is 3.10 (see the ROS section).

## 1. `./isaaclab.sh` flags (verified against the current script)
- `-p` — run a script with the Isaac Sim python or the active conda/uv env. Resolution: `$CONDA_PREFIX` -> `$VIRTUAL_ENV` -> `_isaac_sim/python.sh`. This IS the embedded python: anything importing `isaacsim`/`isaaclab` runs ONLY via `-p`. Add deps with `./isaaclab.sh -p -m pip install <pkg>`.
- `-i [LIB]` — install Isaac Lab extensions + RL frameworks (`all` | `none` | e.g. `rsl_rl`) and CUDA torch into that python. Run once after cloning.
- `-s` — launch the Isaac Sim binary itself; remaining args pass through.
- `-t` — run the repo's pytest. `-f` — pre-commit format/lint. `-n` — scaffold from template (can prompt). `-o` — docker helper. Also `-c`/`-u` (create env), `-d` (docs), `-v` (vscode settings — `-v` is NOT verbose).

## 2. Headless flags
- Always `--headless`. Pin a GPU with `--device cuda:N` or `CUDA_VISIBLE_DEVICES`.
- Scene has ANY camera sensor: also `--enable_cameras`. Without it cameras silently return zeros/black frames — no error, policy trains on garbage. `--video` sets it automatically in train.py/play.py.
- Video evidence: `--video --video_length N` (train: clip every `--video_interval` steps -> `videos/train`; play: one clip -> `<run>/videos/play`, then exit).
- `--livestream 2` = WebRTC private/LAN, `1` = WebRTC public (5.x; native livestream removed; 4.x semantics differed). Human-only debugging aid: costs performance and must NEVER sit on the critical path — evidence comes from logs/videos/checkpoints.

## 3. Canonical commands (rsl_rl path; skrl/rl_games live alongside)
- Run from the IsaacLab repo root — `logs/` is written relative to CWD.
- Smoke: `./isaaclab.sh -p scripts/reinforcement_learning/rsl_rl/train.py --task <TASK> --headless --num_envs 64 --max_iterations 2` — proves registry, assets, GPU, pipeline before any long run.
- Train: same + `--num_envs <N> --seed <S> [--logger tensorboard|wandb|neptune]`.
- Resume: `--resume [--load_run <dir>] [--checkpoint model_*.pt]` (defaults: latest run, latest model).
- Eval: `./isaaclab.sh -p scripts/reinforcement_learning/rsl_rl/play.py --task <TASK> --checkpoint <run>/model_*.pt --num_envs 32 --headless [--real-time]`. Play also exports `exported/policy.pt` (TorchScript) and `exported/policy.onnx` — those, not the training checkpoint, are the deployable artifacts.

## 4. Evidence: where it lands
- `logs/rsl_rl/<experiment_name>/<YYYY-MM-DD_HH-MM-SS>[_<run_name>]/`: `params/env.yaml` + `params/agent.yaml` (the cfg actually used — diff these across runs), `model_*.pt` (each `save_interval` + final), tensorboard `events.out.tfevents*`, `videos/`, logged git state. No `command.txt` exists; recover the command from shell history. File set is version-dependent — `ls` the run dir.
- Never judge training from stdout alone. Read the event file with a throwaway script (tensorboard `EventAccumulator`/`tbparse`) and the checkpoint (`torch.load`), or diff `params/*.yaml`. Faster signal: short `--num_envs`/`--max_iterations` run, or `play.py` on the latest checkpoint.

## 5. First-run cost: slow is normal
- First launch compiles shaders and warms caches — "several minutes" is documented, 5-15 min happens. A second concurrent Isaac Sim instance starts slower still and may LOOK hung. Env creation also scales with `--num_envs`.
- Caches reach GBs in `~/.cache/ov`, `~/.local/share/ov`, `~/.cache/nvidia/GLCache`; pip installs also fill `<env>/lib/python3.*/site-packages/omni/cache` (`isaacsim[all,extscache]`). Layout is version-dependent; keep >= 50 GB free.
- Working vs hang: `nvidia-smi` — a live `kit` process holds GBs of VRAM; `tail` the log, check lines/timestamps still advance. Stuck = no VRAM held, no log movement, 0 GPU util for minutes.
- `export OMNI_KIT_ACCEPT_EULA=YES` (containers: `ACCEPT_EULA=Y`) so headless never stalls on the EULA prompt.

## 6. Signature -> cause -> fix
- Import/wheel/`.so` errors for `isaacsim`/`isaaclab` -> python != pairing, or GLIBC < 2.35 on pip installs -> rebuild env at the right python / use the binary install.
- Startup fails with CUDA/driver errors -> driver below the release's tested line (5.x: Linux 580.65.06+; 4.5: 535.216.01+ on newer kernels) -> latest production-branch driver. A100/H100 (no RT cores) are unsupported.
- Camera obs zeros / black video, no error -> `--enable_cameras` missing.
- "collisionStackSize buffer overflow" / "Patch buffer overflow" / "PxgDynamicsMemoryConfig::foundLostPairsCapacity" -> GPU PhysX buffers are allocated once at sim start and never grow -> raise the matching `PhysxCfg` field (`gpu_collision_stack_size`, `gpu_max_rigid_patch_count`, `gpu_found_lost_pairs_capacity`, `gpu_max_rigid_contact_count`, ...) or cut `--num_envs`. (Field set and import path vary by version.)
- `CUDA out of memory` -> envs x (physics + render) VRAM, or a stale `kit` process holds the GPU -> lower `--num_envs`, drop cameras/`--video`, `nvidia-smi`.
- `Could not find asset at *.usd` -> wrong path for the installed version (Isaac Sim 5.0 moved robot asset paths) or no network (assets fetch over HTTPS).
- Sim steps but the ROS side looks frozen / TF stale -> clock mismatch: nodes missing `use_sim_time:=true`, or sim un-paced (stamp jumps) -> set `use_sim_time` on every node; pace with `--real-time` (play) or a rate limit.
- `import rclpy` fails inside the Isaac python -> Humble python 3.10 != Isaac 5.x python 3.11 -> keep ROS nodes in system python and bridge via topics, or build the workspace against 3.11.

## Do NOT use for
- ROS 2 graph problems (topics, QoS, DDS, launch): `ros2-debug`.
- Writing the policy/env/task code: the project's own code; this skill only runs and reads results.
- Webots/Unity work: their skills.
