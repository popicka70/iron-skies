"""Python Gymnasium-compatible wrapper for the headless C# TrainingEnv host (Spec 0036 Step 3b).

Communicates over stdin/stdout using the zero-copy little-endian ISAI v1 binary protocol.
Works with standard ``python3`` + ``numpy`` out of the box, and exposes native
``gymnasium.spaces.Box`` / ``gymnasium.Env`` integration whenever ``gymnasium`` is installed.
"""

from __future__ import annotations

import fcntl
import os
import struct
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

try:
    import gymnasium as gym
    from gymnasium import spaces as gym_spaces

    _HAS_GYMNASIUM = True
except ImportError:
    gym = None
    gym_spaces = None
    _HAS_GYMNASIUM = False

MAGIC_ISAI = 0x49415349  # "ISAI" little-endian
PROTOCOL_VERSION = 1
OP_RESET = 1
OP_STEP = 2
OP_CLOSE = 3
OBS_DIM = 40
ACT_DIM = 5
SCENARIO_DEFAULT = 255

SCENARIO_NAMES: dict[int, str] = {
    0: "pursuit",
    1: "neutral_merge",
    2: "defensive_break",
    3: "energy_recovery",
    4: "damaged_flight",
    5: "low_alt_dogfight",
    6: "high_speed_dive_cap",
    7: "aerobatic_terrain_recovery",
}


@dataclass(frozen=True)
class BoxSpace:
    """Lightweight Gymnasium Box-compatible fallback when gymnasium is not installed."""

    low: np.ndarray
    high: np.ndarray
    shape: tuple[int, ...]
    dtype: np.dtype

    def sample(self, rng: np.random.Generator | None = None) -> np.ndarray:
        gen = rng if rng is not None else np.random.default_rng()
        return gen.uniform(self.low, self.high, size=self.shape).astype(self.dtype)

    def contains(self, x: Any) -> bool:
        arr = np.asarray(x)
        if arr.shape != self.shape:
            return False
        return bool(np.all(arr >= self.low) and np.all(arr <= self.high))


def _make_box(low: float, high: float, shape: tuple[int, ...], dtype: Any = np.float32) -> Any:
    np_dtype = np.dtype(dtype)
    if _HAS_GYMNASIUM:
        return gym_spaces.Box(low=low, high=high, shape=shape, dtype=np_dtype)
    low_arr = np.full(shape, low, dtype=np_dtype)
    high_arr = np.full(shape, high, dtype=np_dtype)
    return BoxSpace(low=low_arr, high=high_arr, shape=shape, dtype=np_dtype)


def find_repo_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__).resolve()).resolve()
    for parent in (cur, *cur.parents):
        if (parent / "AGENTS.md").is_file() and (parent / "tools" / "ai_training" / "env" / "TrainingEnv.csproj").is_file():
            return parent
    raise FileNotFoundError("Could not locate Iron Skies repository root containing TrainingEnv.csproj")


def ensure_training_env_dll(repo_root: Path | None = None, force_build: bool = False) -> Path:
    """Return path to compiled Release TrainingEnv.dll, building once under a lock if missing or stale."""
    root = repo_root or find_repo_root()
    env_dir = root / "tools" / "ai_training" / "env"
    core_dir = root / "src" / "IronSkies.FlightModel"
    csproj = env_dir / "TrainingEnv.csproj"
    dll = env_dir / "bin" / "Release" / "net10.0" / "TrainingEnv.dll"
    stamp = dll.with_name("TrainingEnv.built")  # its time is the start of the last good build

    def _sources() -> list[Path]:
        # The flight model counts too: a stale one tests old physics, or aborts on newer aircraft data.
        core = [p for ext in ("*.cs", "*.csproj") for p in core_dir.rglob(ext)
                if not {"bin", "obj"} & set(p.relative_to(core_dir).parts)]
        return [csproj, *env_dir.glob("*.cs"), *core]

    def _is_up_to_date() -> bool:
        if not dll.is_file() or not stamp.is_file():
            return False
        built = stamp.stat().st_mtime
        return all(src.stat().st_mtime <= built for src in _sources())

    if not force_build and _is_up_to_date():
        return dll

    lock_path = Path("/tmp/iron-skies-training-env-build.lock")
    with lock_path.open("w") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            if force_build or not _is_up_to_date():
                started = time.time()
                subprocess.run(
                    [
                        "dotnet",
                        "build",
                        "-c",
                        "Release",
                        "--nologo",
                        "--disable-build-servers",
                        str(csproj),
                    ],
                    cwd=str(root),
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                stamp.touch()
                os.utime(stamp, (started, started))
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    if not dll.is_file():
        raise FileNotFoundError(f"TrainingEnv.dll was not produced at {dll}")
    return dll


def _read_exact(stream: Any, size: int) -> bytes:
    buf = bytearray(size)
    view = memoryview(buf)
    offset = 0
    while offset < size:
        n = stream.readinto(view[offset:]) if hasattr(stream, "readinto") else 0
        if n == 0:
            chunk = stream.read(size - offset)
            if not chunk:
                raise EOFError(f"Unexpected EOF from TrainingEnv (read {offset}/{size} bytes)")
            buf[offset : offset + len(chunk)] = chunk
            offset += len(chunk)
        elif n is None:
            raise EOFError(f"Unexpected EOF from TrainingEnv (read {offset}/{size} bytes)")
        else:
            offset += n
    return bytes(buf)


class IronSkiesVecEnv:
    """Batched synchronous vector environment backed by the C# TrainingEnv process."""

    def __init__(
        self,
        num_envs: int = 16,
        threads: int = 4,
        max_steps: int = 30 * 60,
        aircraft: str = "spitfire-mk9",
        opponent: str = "bf109-g6",
        scenario: int = 1,
        opponent_perceives: bool = True,
        aircraft_pool: str | list[str] | tuple[str, ...] | None = None,
        opponent_pool: str | list[str] | tuple[str, ...] | None = None,
        reward_profile: str = "balanced",
        curriculum: str = "standard",
        opponent_policies: str | list[str | Path] | tuple[str | Path, ...] | None = None,
        opponent_policy_prob: float = 0.0,
        repo_root: Path | None = None,
    ) -> None:
        if num_envs < 1 or num_envs > 65535:
            raise ValueError(f"num_envs must be in [1, 65535], got {num_envs}")
        if threads < 1:
            raise ValueError(f"threads must be >= 1, got {threads}")
        if scenario < 0 or scenario >= len(SCENARIO_NAMES):
            raise ValueError(f"scenario must be in [0, {len(SCENARIO_NAMES) - 1}], got {scenario}")

        self.num_envs = int(num_envs)
        self.threads = int(threads)
        self.max_steps = int(max_steps)
        self.default_scenario = int(scenario)

        root = repo_root or find_repo_root()
        dll = ensure_training_env_dll(root)

        cmd = [
            "dotnet",
            "exec",
            str(dll),
            "--ipc",
            "--envs",
            str(self.num_envs),
            "--threads",
            str(self.threads),
            "--max-steps",
            str(self.max_steps),
            "--aircraft",
            aircraft,
            "--opponent",
            opponent,
            "--scenario",
            str(self.default_scenario),
            "--reward-profile",
            reward_profile,
        ]
        if curriculum and curriculum != "standard":
            cmd.extend(["--curriculum", curriculum])
        if aircraft_pool:
            pool_str = aircraft_pool if isinstance(aircraft_pool, str) else ",".join(aircraft_pool)
            if pool_str:
                cmd.extend(["--aircraft-pool", pool_str])
        if opponent_pool:
            pool_str = opponent_pool if isinstance(opponent_pool, str) else ",".join(opponent_pool)
            if pool_str:
                cmd.extend(["--opponent-pool", pool_str])
        if opponent_policies:
            pol_str = (
                opponent_policies
                if isinstance(opponent_policies, str)
                else ",".join(str(p) for p in opponent_policies)
            )
            if pol_str:
                cmd.extend(["--opponent-policy", pol_str, "--opponent-policy-prob", str(float(opponent_policy_prob))])
        if not opponent_perceives:
            cmd.append("--all-seeing-opponent")

        env_vars = os.environ.copy()
        env_vars.setdefault("DOTNET_CLI_TELEMETRY_OPTOUT", "1")
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            env=env_vars,
        )
        assert self._proc.stdin is not None
        assert self._proc.stdout is not None
        self._stdin = self._proc.stdin
        self._stdout = self._proc.stdout

        try:
            ack = _read_exact(self._stdout, 12)
        except Exception as exc:
            err = self._proc.stderr.read().decode("utf-8", errors="replace") if self._proc.stderr else ""
            self.close()
            raise RuntimeError(f"Failed to read INIT_ACK from TrainingEnv: {err}") from exc

        magic, version, ack_envs, obs_dim, act_dim = struct.unpack("<IBHBB3x", ack)
        if magic != MAGIC_ISAI or version != PROTOCOL_VERSION:
            self.close()
            raise RuntimeError(f"Unexpected TrainingEnv protocol header: magic={magic:#x} version={version}")
        if ack_envs != self.num_envs or obs_dim != OBS_DIM or act_dim != ACT_DIM:
            self.close()
            raise RuntimeError(
                f"Shape mismatch from TrainingEnv: envs={ack_envs} obs={obs_dim} act={act_dim}"
            )

        self.single_observation_space = _make_box(-3.0, 3.0, (OBS_DIM,), np.float32)
        self.single_action_space = _make_box(-1.0, 1.0, (ACT_DIM,), np.float32)
        self.observation_space = _make_box(-3.0, 3.0, (self.num_envs, OBS_DIM), np.float32)
        self.action_space = _make_box(-1.0, 1.0, (self.num_envs, ACT_DIM), np.float32)

        self._obs_bytes = self.num_envs * OBS_DIM * 4
        self._reward_bytes = self.num_envs * 4
        self._flag_bytes = self.num_envs
        self._hash_bytes = self.num_envs * 8
        self._step_resp_bytes = (
            self._obs_bytes + self._reward_bytes + 2 * self._flag_bytes + self._hash_bytes
        )
        self._closed = False

    def __enter__(self) -> IronSkiesVecEnv:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def reset(
        self,
        seed: int | list[int] | np.ndarray | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        self._ensure_open()
        if seed is None:
            seeds_arr = np.arange(1, self.num_envs + 1, dtype="<u8")
        elif isinstance(seed, (int, np.integer)):
            base = int(seed)
            seeds_arr = np.arange(base, base + self.num_envs, dtype="<u8")
        else:
            seeds_arr = np.asarray(seed, dtype="<u8")
            if seeds_arr.shape != (self.num_envs,):
                raise ValueError(f"Expected seed shape ({self.num_envs},), got {seeds_arr.shape}")

        if options and "scenarios" in options:
            scen_arr = np.asarray(options["scenarios"], dtype=np.uint8)
            if scen_arr.shape != (self.num_envs,):
                raise ValueError(f"Expected scenarios shape ({self.num_envs},), got {scen_arr.shape}")
        elif options and "scenario" in options:
            scen_arr = np.full(self.num_envs, int(options["scenario"]), dtype=np.uint8)
        else:
            scen_arr = np.full(self.num_envs, SCENARIO_DEFAULT, dtype=np.uint8)

        payload = struct.pack("<B", OP_RESET) + seeds_arr.tobytes() + scen_arr.tobytes()
        self._stdin.write(payload)
        self._stdin.flush()

        raw = _read_exact(self._stdout, self._obs_bytes + self._hash_bytes)
        obs = np.frombuffer(raw, dtype="<f4", count=self.num_envs * OBS_DIM).reshape(
            self.num_envs, OBS_DIM
        ).copy()
        hashes = np.frombuffer(
            raw, dtype="<u8", count=self.num_envs, offset=self._obs_bytes
        ).copy()
        return obs, {"state_hashes": hashes}

    def step(
        self, actions: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
        self._ensure_open()
        act = np.asarray(actions, dtype="<f4")
        if act.shape != (self.num_envs, ACT_DIM):
            raise ValueError(f"Expected actions shape ({self.num_envs}, {ACT_DIM}), got {act.shape}")
        if not act.flags["C_CONTIGUOUS"]:
            act = np.ascontiguousarray(act)

        self._stdin.write(struct.pack("<B", OP_STEP) + act.tobytes())
        self._stdin.flush()

        raw = _read_exact(self._stdout, self._step_resp_bytes)
        off = 0
        obs = np.frombuffer(raw, dtype="<f4", count=self.num_envs * OBS_DIM, offset=off).reshape(
            self.num_envs, OBS_DIM
        ).copy()
        off += self._obs_bytes

        rewards = np.frombuffer(raw, dtype="<f4", count=self.num_envs, offset=off).copy()
        off += self._reward_bytes

        raw_term = np.frombuffer(raw, dtype=np.uint8, count=self.num_envs, offset=off).copy()
        terminated = raw_term != 0
        off += self._flag_bytes

        truncated = np.frombuffer(raw, dtype=np.bool_, count=self.num_envs, offset=off).copy()
        off += self._flag_bytes

        episode_hashes = np.frombuffer(raw, dtype="<u8", count=self.num_envs, offset=off).copy()
        return obs, rewards, terminated, truncated, {
            "episode_hashes": episode_hashes,
            "outcome": raw_term,
        }

    def close(self) -> None:
        if getattr(self, "_closed", True):
            return
        self._closed = True
        try:
            self._stdin.write(struct.pack("<B", OP_CLOSE))
            self._stdin.flush()
            self._stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=2.0)
        finally:
            if self._proc.stdout is not None:
                self._proc.stdout.close()
            if self._proc.stderr is not None:
                self._proc.stderr.close()

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("IronSkiesVecEnv is closed")
        if self._proc.poll() is not None:
            err = self._proc.stderr.read().decode("utf-8", errors="replace") if self._proc.stderr else ""
            raise RuntimeError(f"TrainingEnv exited unexpectedly with code {self._proc.returncode}: {err}")


if _HAS_GYMNASIUM:

    class IronSkiesSingleEnv(gym.Env):  # type: ignore[misc]
        """Single-agent Gymnasium Env wrapper around IronSkiesVecEnv(num_envs=1)."""

        metadata = {"render_modes": []}

        def __init__(self, **kwargs: Any) -> None:
            super().__init__()
            kwargs["num_envs"] = 1
            kwargs.setdefault("threads", 1)
            self._vec = IronSkiesVecEnv(**kwargs)
            self.observation_space = self._vec.single_observation_space
            self.action_space = self._vec.single_action_space

        def reset(
            self,
            *,
            seed: int | None = None,
            options: dict[str, Any] | None = None,
        ) -> tuple[np.ndarray, dict[str, Any]]:
            super().reset(seed=seed)
            obs, info = self._vec.reset(seed=seed, options=options)
            return obs[0], {"state_hash": int(info["state_hashes"][0])}

        def step(
            self, action: np.ndarray
        ) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
            act = np.asarray(action, dtype=np.float32).reshape(1, ACT_DIM)
            obs, rewards, term, trunc, info = self._vec.step(act)
            return (
                obs[0],
                float(rewards[0]),
                bool(term[0]),
                bool(trunc[0]),
                {"episode_hash": int(info["episode_hashes"][0])},
            )

        def close(self) -> None:
            self._vec.close()
