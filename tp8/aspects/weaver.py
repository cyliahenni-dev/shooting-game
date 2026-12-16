"""ASPECT-ORIENTED PROGRAMMING in a few lines of Python.

  Aspect        a class that groups pieces of advice (for example: logging)
  Join point    a method of an existing class, at the moment it is called
  Pointcut      the choice of join points:  @around(Monster, 'take_hit')
  Advice        the code that runs at the join point: before, after_returning or around
  Weaving       replacing each chosen method by a wrapper that runs the advice around the original

The classes that are woven are never edited: they do not even know that an aspect exists.
A bug in an advice never breaks the game (the error is kept in weaver.errors), and unweave()
puts every original method back."""
import functools
from dataclasses import dataclass


class AopError(Exception):
    """Base of the errors of the weaver."""


class PointcutError(AopError):
    """A pointcut matches no method (was it renamed?) or points to something that is not a plain method."""


class WeaveError(AopError):
    """The aspect is already woven."""


@dataclass(frozen=True)
class Advice:
    kind: str            # 'before', 'after_returning' or 'around'
    owner: type          # the class of the pointcut
    name: str            # the method
    subclasses: bool     # also the subclasses that redefine the method?
    func: object         # the advice itself


class JoinPoint:
    """What an advice can see of the call it intercepts."""

    def __init__(self, target, method, args, kwargs, original):
        self.target, self.method, self.args, self.kwargs = target, method, args, kwargs
        self.result = None
        self.proceeded = False
        self._original = original

    def arg(self, index, name, default=None):
        """An argument of the call, given by position or by name."""
        if name in self.kwargs:
            return self.kwargs[name]
        return self.args[index] if index < len(self.args) else default

    def proceed(self, *args, **kwargs):
        """(around) Run the real method: with the same arguments, or with new ones."""
        if args or kwargs:
            self.args, self.kwargs = args, kwargs
        self.result = self._original(self.target, *self.args, **self.kwargs)
        self.proceeded = True
        return self.result


def _marker(kind):
    def pointcut(owner, name, subclasses=False):
        def mark(func):
            func.__dict__.setdefault("_advice_marks", []).append((kind, owner, name, subclasses))
            return func
        return mark
    return pointcut


before = _marker("before")                    # runs before the method
after_returning = _marker("after_returning")  # runs after it, and sees jp.result
around = _marker("around")                    # runs instead: calls jp.proceed() itself and returns the result


class Aspect:
    """Inherit from it and write methods decorated with @before, @after_returning or @around."""

    def advice(self):
        found = []
        for attribute in dir(type(self)):
            member = getattr(type(self), attribute)
            for kind, owner, name, subclasses in getattr(member, "_advice_marks", []):
                found.append(Advice(kind, owner, name, subclasses, member))
        return found


def _all_subclasses(cls):
    seen = []
    for sub in cls.__subclasses__():
        if sub not in seen:
            seen.append(sub)
        seen += [s for s in _all_subclasses(sub) if s not in seen]
    return seen


_FAILED = object()


class Weaver:
    def __init__(self, swallow_errors=True):
        self.swallow_errors = swallow_errors
        self.errors = []                 # (method, exception) of the advice that failed
        self._originals = {}             # (class, method name) -> the original function
        self._aspects = []

    @property
    def woven_count(self):
        """How many methods are wrapped now."""
        return len(self._originals)

    def weave(self, aspect):
        """Wrap every method chosen by the pointcuts of the aspect. All or nothing: if one pointcut
        is wrong, an error is raised and no method has been changed."""
        if any(a is aspect for a in self._aspects):
            raise WeaveError("this aspect is already woven")
        plan = [(advice, self._targets(advice)) for advice in aspect.advice()]
        for advice, targets in plan:
            for cls in targets:
                current = cls.__dict__[advice.name]
                self._originals.setdefault((cls, advice.name), current)
                setattr(cls, advice.name, self._wrapper(current, advice, aspect))
        self._aspects.append(aspect)

    def unweave(self):
        """Put every original method back."""
        for (cls, name), original in self._originals.items():
            setattr(cls, name, original)
        self._originals.clear()
        self._aspects.clear()

    # ------------------------------------------------------------------ inside
    @staticmethod
    def _targets(advice):
        classes = [advice.owner] + (_all_subclasses(advice.owner) if advice.subclasses else [])
        targets = []
        for cls in classes:
            member = cls.__dict__.get(advice.name)
            if member is None:
                continue
            if isinstance(member, (staticmethod, classmethod, property)) or not callable(member):
                raise PointcutError("%s.%s is not a plain method" % (cls.__name__, advice.name))
            targets.append(cls)
        if not targets:
            raise PointcutError("the pointcut %s.%s matches no method" % (advice.owner.__name__, advice.name))
        return targets

    def _run(self, func, aspect, joinpoint, default=None):
        try:
            return func(aspect, joinpoint)
        except Exception as error:               # an advice must never break the game
            if not self.swallow_errors:
                raise
            self.errors.append((joinpoint.method, error))
            return default

    def _wrapper(self, original, advice, aspect):
        weaver, func, kind, name = self, advice.func, advice.kind, advice.name

        @functools.wraps(original)
        def wrapper(target, *args, **kwargs):
            joinpoint = JoinPoint(target, name, args, kwargs, original)
            if kind == "before":
                weaver._run(func, aspect, joinpoint)
                return original(target, *args, **kwargs)
            if kind == "after_returning":
                joinpoint.result = original(target, *args, **kwargs)
                joinpoint.proceeded = True
                weaver._run(func, aspect, joinpoint)
                return joinpoint.result
            value = weaver._run(func, aspect, joinpoint, default=_FAILED)       # around
            if value is _FAILED:                                                # the advice failed:
                return joinpoint.result if joinpoint.proceeded else original(target, *args, **kwargs)
            return value
        return wrapper
