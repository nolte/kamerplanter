"""The backfill locks in Valkey (REQ-055 PS-SEC-037, F-26)."""

from __future__ import annotations

from typing import Protocol

import structlog
from redis.exceptions import RedisError

from app.common.log_privacy import loggable_error
from app.domain.interfaces.plant_event_run_lock import IPlantEventRunLock, RunLockUnavailableError

logger = structlog.get_logger(__name__)

_PREFIX = "kp:plant-events:"

#: Compare and set, compare and delete: a lock that expired and was taken by another run is not touched.
_HOLD = (
    "local held = redis.call('get', KEYS[1]) "
    "if held and held ~= ARGV[1] then return 0 end "
    "redis.call('set', KEYS[1], ARGV[1], 'EX', ARGV[2]) return 1"
)
_RELEASE = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"


class _ScriptingRedis(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: str) -> object: ...


class RedisPlantEventRunLock(IPlantEventRunLock):
    def __init__(self, redis_client: _ScriptingRedis) -> None:
        self._redis = redis_client

    def hold(self, name: str, token: str, *, seconds: int) -> bool:
        try:
            return bool(self._redis.eval(_HOLD, 1, _PREFIX + name, token, str(seconds)))
        except (RedisError, OSError) as exc:
            logger.warning("plant_event_run_lock_unavailable", error=loggable_error(exc))
            raise RunLockUnavailableError from exc

    def release(self, name: str, token: str) -> None:
        try:
            self._redis.eval(_RELEASE, 1, _PREFIX + name, token)
        except (RedisError, OSError) as exc:
            logger.warning("plant_event_run_lock_release_failed", error=loggable_error(exc))
