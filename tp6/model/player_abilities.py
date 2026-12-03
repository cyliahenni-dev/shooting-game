"""DECORATOR pattern: temporary abilities that wrap the player.

  Component            the player (Player)
  Decorator (base)     PlayerDecorator      looks exactly like the player and passes everything to the
                                            player it wraps
  Concrete decorators  Invincibility, SpeedBoost, AttackBoost     each one changes ONE thing

A decorator can wrap a player or another decorator, so abilities stack: a player can be invincible,
fast and strong at the same time, and each ability ends by itself when its time is over.
The rest of the game does not know the difference: it uses `board.player` as before.
To add an ability, write a new PlayerDecorator: nothing else changes."""


class PlayerDecorator:
    kind = "ability"            # the view shows each kind in its own color
    name = "Ability"
    duration = 30.0             # seconds

    def __init__(self, inner):
        object.__setattr__(self, "inner", inner)                  # the player (or decorator) it wraps
        object.__setattr__(self, "remaining", float(self.duration))

    # ---- transparent: what the decorator does not define is the business of the wrapped player
    def __getattr__(self, name):
        if name == "inner":
            raise AttributeError(name)
        return getattr(self.inner, name)

    def __setattr__(self, name, value):
        if name in ("inner", "remaining"):
            object.__setattr__(self, name, value)
        else:
            setattr(self.inner, name, value)                      # for example: player.score += 10

    # ---- life of the ability
    @property
    def expired(self):
        return self.remaining <= 0

    def refresh(self):
        """Picked up again while still active: the time starts over (no second copy)."""
        self.remaining = float(self.duration)

    def active_abilities(self):
        """Every ability wrapped around the player, from the outside to the inside."""
        return [self] + self.inner.active_abilities()

    def update(self, dt):
        self.remaining -= dt
        return self.inner.update(dt)


class Invincibility(PlayerDecorator):
    """No damage at all, for one minute."""
    kind, name, duration = "shield", "Invincible", 60.0

    def take_damage(self, amount, member=None):
        if self.expired:
            self.inner.take_damage(amount, member)


class SpeedBoost(PlayerDecorator):
    """Moves faster."""
    kind, name, duration = "speed", "Speed", 30.0
    FACTOR = 1.6

    def move(self, move_dir, dt, width, height):
        self.inner.move(move_dir, dt * (1.0 if self.expired else self.FACTOR), width, height)


class AttackBoost(PlayerDecorator):
    """Every bullet hits harder."""
    kind, name, duration = "power", "Power", 30.0
    FACTOR = 1.5

    def _boost(self, bullets):
        if not self.expired:
            for bullet in bullets:
                bullet.damage = round(bullet.damage * self.FACTOR, 1)
        return bullets

    def shoot(self):
        return self._boost(self.inner.shoot())

    def update(self, dt):
        return self._boost(super().update(dt))                    # also the bullets of a burst


def grant(player, ability_class):
    """The player with one more ability. If it is already active, its time starts over."""
    node = player
    while isinstance(node, PlayerDecorator):
        if type(node) is ability_class:
            node.refresh()
            return player
        node = node.inner
    return ability_class(player)


def strip_expired(player):
    """The player without the abilities that ran out. The others stay in place."""
    if not isinstance(player, PlayerDecorator):
        return player
    inner = strip_expired(player.inner)
    if player.expired:
        return inner
    player.inner = inner
    return player
