"""ASPECTS: concerns that cut across the game (logging) and are woven in from outside.
Nothing in model, view or controller imports this package.

The names are loaded when they are first used, so that reading a log (aspects.log_summary) or using the
weaver alone never needs the game, or pygame."""
import importlib

_EXPORTS = {
    "install_logging": "aspects.game_logging", "GameLoggingAspect": "aspects.game_logging",
    "make_logger": "aspects.game_logging",
    "Aspect": "aspects.weaver", "Weaver": "aspects.weaver", "JoinPoint": "aspects.weaver",
    "PointcutError": "aspects.weaver", "WeaveError": "aspects.weaver",
    "before": "aspects.weaver", "after_returning": "aspects.weaver", "around": "aspects.weaver",
}


def __getattr__(name):
    if name in _EXPORTS:
        return getattr(importlib.import_module(_EXPORTS[name]), name)
    raise AttributeError("module 'aspects' has no attribute %r" % name)
